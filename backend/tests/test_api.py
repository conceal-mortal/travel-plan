"""API 层测试：端点契约、错误处理、SSE 流。

这些用例用 ``respx`` 拦截高德与 LLM 的 HTTP 调用，不消耗真实配额。
"""

from __future__ import annotations

import json

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.api.main import app

BASE = "https://restapi.amap.com"

DISTRICT_OK = {
    "status": "1",
    "info": "OK",
    "infocode": "10000",
    "districts": [
        {"adcode": "330100", "citycode": "0571", "center": "120.209903,30.246566"}
    ],
}

POI_OK = {
    "status": "1",
    "info": "OK",
    "infocode": "10000",
    "pois": [
        {
            "id": "B023B13L9M",
            "name": "杭州西湖风景名胜区",
            "type": "风景名胜",
            "address": "龙井路1号",
            "location": "120.121358,30.222692",
            "biz_ext": {"rating": "4.7"},
        }
    ],
}

WEATHER_OK = {
    "status": "1",
    "info": "OK",
    "infocode": "10000",
    "forecasts": [
        {
            "casts": [
                {
                    "date": "2026-11-01",
                    "dayweather": "多云",
                    "nightweather": "晴",
                    "daytemp": "20",
                    "nighttemp": "12",
                    "daywind": "西南",
                    "daypower": "1-3",
                }
            ]
        }
    ],
}


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


class TestMetaEndpoints:
    def test_root(self, client: TestClient) -> None:
        r = client.get("/")
        assert r.status_code == 200
        body = r.json()
        assert body["version"] == "2.0.0"
        assert body["engine"] == "langgraph"

    def test_health_is_lightweight(self, client: TestClient) -> None:
        """存活探针不探测外部依赖，必须快速返回。"""
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "healthy"

    def test_ready(self, client: TestClient) -> None:
        r = client.get("/ready")
        assert r.status_code == 200
        assert r.json()["status"] == "ready"

    def test_request_id_header_present(self, client: TestClient) -> None:
        r = client.get("/health")
        assert r.headers.get("x-request-id")

    def test_openapi_has_all_routes(self, client: TestClient) -> None:
        paths = client.get("/openapi.json").json()["paths"]
        expected = {
            "/api/trip/plan",
            "/api/trip/plan/stream",
            "/api/trip/health",
            "/api/poi/search",
            "/api/poi/detail/{poi_id}",
            "/api/poi/photo",
            "/api/map/poi",
            "/api/map/weather",
            "/api/map/route",
            "/api/map/health",
        }
        assert expected <= set(paths)


class TestPOIRoutes:
    @respx.mock
    def test_search_returns_real_data(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/config/district").mock(
            return_value=httpx.Response(200, json=DISTRICT_OK)
        )
        respx.get(f"{BASE}/v3/place/text").mock(
            return_value=httpx.Response(200, json=POI_OK)
        )
        r = client.get("/api/poi/search", params={"keywords": "西湖", "city": "杭州"})
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        assert len(body["data"]) == 1
        assert body["data"][0]["id"] == "B023B13L9M"
        assert body["data"][0]["location"]["longitude"] == pytest.approx(120.121358)

    @respx.mock
    def test_search_upstream_failure_returns_error_not_empty(
        self, client: TestClient
    ) -> None:
        """回归测试：上游失败绝不能返回 success=True + 空列表，且不泄露第三方内部路径与错误码。"""
        respx.get(f"{BASE}/v3/config/district").mock(
            return_value=httpx.Response(200, json=DISTRICT_OK)
        )
        respx.get(f"{BASE}/v3/place/text").mock(
            return_value=httpx.Response(
                200,
                json={"status": "0", "info": "INVALID_USER_KEY", "infocode": "10001"},
            )
        )
        r = client.get("/api/poi/search", params={"keywords": "西湖", "city": "杭州"})
        assert r.status_code == 502
        body = r.json()
        assert body["success"] is False
        assert body["code"] == "upstream_error"
        assert body["message"]
        assert "INVALID_USER_KEY" not in body["message"]
        assert "/v3/place/text" not in r.text
        assert "10001" not in r.text

    @respx.mock
    def test_detail_returns_404_when_missing(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/place/detail").mock(
            return_value=httpx.Response(
                200, json={"status": "1", "info": "OK", "infocode": "10000", "pois": []}
            )
        )
        r = client.get("/api/poi/detail/NOT_EXIST")
        assert r.status_code == 404
        body = r.json()
        # 回归（SpecFuzz Bug #2）：404 必须符合统一 ErrorResponse 契约
        assert body["success"] is False
        assert body["code"] == "not_found"
        assert "NOT_EXIST" in body["message"]
        assert "request_id" in body

    def test_search_requires_keywords(self, client: TestClient) -> None:
        r = client.get("/api/poi/search", params={"city": "杭州"})
        assert r.status_code == 422

    @respx.mock
    def test_photo_returns_url_when_unsplash_responds(self, client: TestClient) -> None:
        respx.get("https://api.unsplash.com/search/photos").mock(
            return_value=httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "urls": {
                                "regular": "https://images.unsplash.com/photo-1.jpg",
                                "small": "https://images.unsplash.com/photo-1-s.jpg",
                            }
                        }
                    ]
                },
            )
        )
        r = client.get("/api/poi/photo", params={"name": "西湖"})
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        assert body["data"]["photo_url"] == "https://images.unsplash.com/photo-1.jpg"

    @respx.mock
    def test_photo_returns_null_when_no_match(self, client: TestClient) -> None:
        respx.get("https://api.unsplash.com/search/photos").mock(
            return_value=httpx.Response(200, json={"results": []})
        )
        r = client.get("/api/poi/photo", params={"name": "不存在的景点"})
        assert r.status_code == 200
        assert r.json()["data"]["photo_url"] is None


class TestMapRoutes:
    @respx.mock
    def test_poi(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/config/district").mock(
            return_value=httpx.Response(200, json=DISTRICT_OK)
        )
        respx.get(f"{BASE}/v3/place/text").mock(
            return_value=httpx.Response(200, json=POI_OK)
        )
        r = client.get("/api/map/poi", params={"keywords": "西湖", "city": "杭州"})
        assert r.status_code == 200
        assert r.json()["success"] is True

    @respx.mock
    def test_poi_rejects_unknown_city_without_hitting_place_text(
        self, client: TestClient
    ) -> None:
        """回归（SpecFuzz Bug #5）：不存在城市前置拦截返回 422，不消耗 /v3/place/text 配额。"""
        respx.get(f"{BASE}/v3/config/district").mock(
            return_value=httpx.Response(
                200, json={"status": "1", "info": "OK", "infocode": "10000", "districts": []}
            )
        )
        poi_route = respx.get(f"{BASE}/v3/place/text").mock(
            return_value=httpx.Response(
                200,
                json={
                    "status": "0",
                    "info": "USER_ABROAD_DAILY_QUERY_OVER_LIMIT",
                    "infocode": "10045",
                },
            )
        )
        r = client.get(
            "/api/map/poi",
            params={"keywords": "西湖", "city": "火星不存在的城市XYZ"},
        )
        assert r.status_code == 422
        assert not poi_route.called
        body = r.json()
        assert body["success"] is False
        assert body["code"] == "invalid_city"
        assert "10045" not in r.text
        assert "/v3/place/text" not in r.text

    @respx.mock
    def test_weather_rejects_unknown_city_with_422(self, client: TestClient) -> None:
        """回归（SpecFuzz Bug #4）：不存在城市查天气返回 422 而非 502。"""
        respx.get(f"{BASE}/v3/config/district").mock(
            return_value=httpx.Response(
                200, json={"status": "1", "info": "OK", "infocode": "10000", "districts": []}
            )
        )
        r = client.get("/api/map/weather", params={"city": "火星不存在的城市XYZ"})
        assert r.status_code == 422
        body = r.json()
        assert body["success"] is False
        assert body["code"] == "invalid_city"
        assert body["message"]

    @respx.mock
    def test_weather(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/config/district").mock(
            return_value=httpx.Response(200, json=DISTRICT_OK)
        )
        respx.get(f"{BASE}/v3/weather/weatherInfo").mock(
            return_value=httpx.Response(200, json=WEATHER_OK)
        )
        r = client.get("/api/map/weather", params={"city": "杭州"})
        assert r.status_code == 200
        body = r.json()
        assert body["data"][0]["day_temp"] == 20

    def test_weather_rejects_bad_days(self, client: TestClient) -> None:
        r = client.get("/api/map/weather", params={"city": "杭州", "days": 9})
        assert r.status_code == 422

    @respx.mock
    def test_route(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/direction/driving").mock(
            return_value=httpx.Response(
                200,
                json={
                    "status": "1",
                    "info": "OK",
                    "infocode": "10000",
                    "route": {"paths": [{"distance": "8443", "duration": "2295"}]},
                },
            )
        )
        r = client.post(
            "/api/map/route",
            json={
                "origin_longitude": 120.1,
                "origin_latitude": 30.2,
                "destination_longitude": 120.2,
                "destination_latitude": 30.3,
            },
        )
        assert r.status_code == 200
        assert r.json()["data"]["duration"] == 2295

    @respx.mock
    def test_day_route(self, client: TestClient) -> None:
        """按天路线：一次请求拿回沿真实道路的 polyline。"""
        respx.get(f"{BASE}/v3/direction/walking").mock(
            return_value=httpx.Response(
                200,
                json={
                    "status": "1",
                    "info": "OK",
                    "infocode": "10000",
                    "route": {
                        "paths": [
                            {
                                "distance": "1200",
                                "duration": "900",
                                "steps": [{"polyline": "120.1,30.2;120.2,30.3"}],
                            }
                        ]
                    },
                },
            )
        )
        r = client.post(
            "/api/map/day-route",
            json={
                "waypoints": [
                    {"longitude": 120.1, "latitude": 30.2},
                    {"longitude": 120.2, "latitude": 30.3},
                ]
            },
        )
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        data = body["data"]
        # 默认步行（市内景点串联）
        assert data["route_type"] == "walking"
        assert data["distance"] == pytest.approx(1200)
        assert data["duration"] == 900
        assert data["degraded"] is False
        assert len(data["polyline"]) == 2
        assert data["polyline"][0] == pytest.approx([120.1, 30.2])

    def test_day_route_rejects_single_waypoint(self, client: TestClient) -> None:
        r = client.post(
            "/api/map/day-route",
            json={"waypoints": [{"longitude": 120.1, "latitude": 30.2}]},
        )
        assert r.status_code == 422

    def test_day_route_rejects_identical_waypoints(self, client: TestClient) -> None:
        """回归（SpecFuzz Bug #4）：极值相同坐标 [(0,0), (0,0)] 返回 422 ErrorResponse 而非 502。"""
        r = client.post(
            "/api/map/day-route",
            json={
                "waypoints": [
                    {"longitude": 0.0, "latitude": 0.0},
                    {"longitude": 0.0, "latitude": 0.0},
                ],
                "route_type": "walking",
            },
        )
        assert r.status_code == 422
        body = r.json()
        assert body["success"] is False
        assert body["code"] == "validation_error"
        assert "相同" in body["message"]

    @respx.mock
    def test_day_route_unroutable_coordinates_degrades_gracefully(
        self, client: TestClient
    ) -> None:
        """回归（SpecFuzz Bug #4）：海面等周边无道路坐标，按与 /route 一致口径返回 200 success=False。"""
        respx.get(f"{BASE}/v3/direction/walking").mock(
            return_value=httpx.Response(
                200,
                json={"status": "0", "info": "NO_ROADS_NEARBY", "infocode": "20800"},
            )
        )
        r = client.post(
            "/api/map/day-route",
            json={
                "waypoints": [
                    {"longitude": 0.0, "latitude": 0.0},
                    {"longitude": 0.01, "latitude": 0.01},
                ],
                "route_type": "walking",
            },
        )
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is False
        assert body["data"] is None
        assert "未找到可行路线" in body["message"]

    @respx.mock
    def test_day_route_upstream_failure_returns_502(
        self, client: TestClient
    ) -> None:
        """回归：上游全段失败必须 502 + success=false，不能返回空路线冒充成功。"""
        respx.get(f"{BASE}/v3/direction/walking").mock(
            return_value=httpx.Response(
                200,
                json={"status": "0", "info": "INVALID_USER_KEY", "infocode": "10001"},
            )
        )
        r = client.post(
            "/api/map/day-route",
            json={
                "waypoints": [
                    {"longitude": 120.1, "latitude": 30.2},
                    {"longitude": 120.2, "latitude": 30.3},
                ]
            },
        )
        assert r.status_code == 502
        body = r.json()
        assert body["success"] is False
        assert body["code"] == "upstream_error"

    @respx.mock
    def test_map_health_reports_degraded_on_failure(
        self, client: TestClient
    ) -> None:
        """回归测试：旧实现永远返回 healthy，即使工具链完全失效。"""
        respx.get(f"{BASE}/v3/config/district").mock(
            return_value=httpx.Response(
                200,
                json={"status": "0", "info": "INVALID_USER_KEY", "infocode": "10001"},
            )
        )
        r = client.get("/api/map/health")
        assert r.status_code == 503
        assert r.json()["status"] != "healthy"


class TestValidation:
    def test_plan_rejects_reversed_dates(self, client: TestClient) -> None:
        r = client.post(
            "/api/trip/plan",
            json={"city": "杭州", "start_date": "2026-11-05", "end_date": "2026-11-01"},
        )
        assert r.status_code == 422

    def test_plan_rejects_over_30_days(self, client: TestClient) -> None:
        r = client.post(
            "/api/trip/plan",
            json={"city": "杭州", "start_date": "2026-01-01", "end_date": "2026-03-01"},
        )
        assert r.status_code == 422

    def test_plan_rejects_non_iso_date(self, client: TestClient) -> None:
        """旧版把日期当裸 str，会接受 "2025/12/01" 并继续执行。"""
        r = client.post(
            "/api/trip/plan",
            json={"city": "杭州", "start_date": "2025/12/01", "end_date": "2025/12/02"},
        )
        assert r.status_code == 422

    def test_error_response_shape(self, client: TestClient) -> None:
        """回归（SpecFuzz Bug #2）：422 校验错误必须返回统一 ErrorResponse 结构。"""
        r = client.post("/api/trip/plan", json={"city": ""})
        assert r.status_code == 422
        body = r.json()
        assert body["success"] is False
        assert body["code"] == "validation_error"
        assert isinstance(body["message"], str) and body["message"]
        assert "detail" in body
        assert "request_id" in body

    def test_openapi_stream_declares_sse_and_422_uses_error_response(
        self, client: TestClient
    ) -> None:
        """回归（SpecFuzz Bug #2 & #3）：SSE 声明 text/event-stream，422 声明 ErrorResponse。"""
        spec = client.get("/openapi.json").json()
        stream_200 = spec["paths"]["/api/trip/plan/stream"]["post"]["responses"]["200"]
        assert "text/event-stream" in stream_200["content"]
        assert "application/json" not in stream_200["content"]

        plan_422 = spec["paths"]["/api/trip/plan"]["post"]["responses"]["422"]
        schema_ref = plan_422["content"]["application/json"]["schema"].get("$ref", "")
        assert schema_ref.endswith("/ErrorResponse")

    @respx.mock
    def test_plan_rejects_unknown_city_with_422_not_502(self, client: TestClient) -> None:
        """回归（SpecFuzz Bug #1）：无法解析城市（如 sample）快速返回 422，不再 502 空指针。"""
        respx.get(f"{BASE}/v3/config/district").mock(
            return_value=httpx.Response(
                200, json={"status": "1", "info": "OK", "infocode": "10000", "districts": []}
            )
        )
        r = client.post(
            "/api/trip/plan",
            json={"city": "sample", "start_date": "2026-06-01", "end_date": "2026-06-01"},
        )
        assert r.status_code == 422
        body = r.json()
        assert body["success"] is False
        assert body["code"] == "invalid_city"
        assert "NoneType" not in body["message"]
        assert "sample" in body["message"]


class TestRateLimitMiddleware:
    """限流中间件的单元测试。

    全局 ``RATE_LIMIT_PER_MINUTE=0`` 让其余用例不受影响，这里直接构造
    中间件与最小 FastAPI 应用来验证行为。
    """

    @staticmethod
    def _build_app(
        limit: int, group_limits: dict[str, int] | None = None
    ) -> object:
        from fastapi import FastAPI
        from fastapi.responses import JSONResponse

        from app.api.middleware import RateLimitMiddleware

        app = FastAPI()

        @app.get("/api/probe")
        async def _probe() -> dict[str, str]:
            return {"ok": "1"}

        @app.post("/api/trip/plan")
        async def _plan(fail_422: bool = False) -> JSONResponse:
            if fail_422:
                return JSONResponse(status_code=422, content={"success": False, "message": "bad"})
            return JSONResponse(status_code=200, content={"ok": "1"})

        @app.get("/api/map/poi")
        async def _map_poi() -> dict[str, str]:
            return {"ok": "1"}

        @app.get("/api/map/health")
        async def _map_health() -> dict[str, str]:
            return {"status": "healthy"}

        @app.get("/api/trip/health")
        async def _trip_health() -> dict[str, str]:
            return {"status": "healthy"}

        @app.get("/health")
        async def _health() -> dict[str, str]:
            return {"status": "healthy"}

        app.add_middleware(
            RateLimitMiddleware, limit=limit, group_limits=group_limits
        )
        return app

    def test_allows_requests_under_limit(self) -> None:
        with TestClient(self._build_app(limit=3)) as c:
            for _ in range(3):
                assert c.get("/api/probe").status_code == 200

    def test_blocks_requests_over_limit(self) -> None:
        with TestClient(self._build_app(limit=2)) as c:
            assert c.get("/api/probe").status_code == 200
            assert c.get("/api/probe").status_code == 200
            r = c.get("/api/probe")
            assert r.status_code == 429
            body = r.json()
            assert body["success"] is False
            assert body["code"] == "rate_limited"
            assert "每分钟最多 2 次" in body["message"]

    def test_returns_retry_after_header(self) -> None:
        with TestClient(self._build_app(limit=1)) as c:
            assert c.get("/api/probe").status_code == 200
            r = c.get("/api/probe")
            assert r.status_code == 429
            assert int(r.headers["retry-after"]) >= 1

    def test_does_not_throttle_health_probe(self) -> None:
        """回归（SpecFuzz Bug #6）：/health 及 /api/*/health 均必须豁免限流。"""
        with TestClient(self._build_app(limit=1)) as c:
            assert c.get("/api/probe").status_code == 200
            assert c.get("/api/probe").status_code == 429
            for _ in range(5):
                assert c.get("/health").status_code == 200
                assert c.get("/api/map/health").status_code == 200
                assert c.get("/api/trip/health").status_code == 200

    def test_isolates_buckets_across_groups_and_refunds_plan_422(self) -> None:
        """回归（SpecFuzz Bug #6）：不同分组互不连坐，且 trip_plan 的 422 不消耗配额。"""
        app = self._build_app(limit=1, group_limits={"trip_plan": 1, "map": 3})
        with TestClient(app) as c:
            # 多次 422 不应耗尽 trip_plan 配额
            for _ in range(3):
                assert c.post("/api/trip/plan?fail_422=true").status_code == 422
            assert c.post("/api/trip/plan").status_code == 200
            assert c.post("/api/trip/plan").status_code == 429

            # trip_plan 打满后，map 分组仍保有独立配额，健康检查完全畅通
            for _ in range(3):
                assert c.get("/api/map/poi").status_code == 200
            assert c.get("/api/map/poi").status_code == 429
            assert c.get("/api/map/health").status_code == 200
            assert c.get("/api/trip/health").status_code == 200

    def test_limit_zero_disables_middleware(self) -> None:
        with TestClient(self._build_app(limit=0)) as c:
            for _ in range(10):
                assert c.get("/api/probe").status_code == 200
