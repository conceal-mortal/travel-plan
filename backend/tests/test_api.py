"""API 层测试：端点契约、错误处理、SSE 声明与限流中间件。"""

from __future__ import annotations

import pytest
import respx
from fastapi.testclient import TestClient

from app.api.main import app
from tests._fixtures import BASE, DISTRICT_EMPTY, DISTRICT_OK, POI_OK, WEATHER_OK, amap_err, resp, route_ok


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


class TestMetaEndpoints:
    def test_root(self, client: TestClient) -> None:
        r = client.get("/")
        assert r.status_code == 200 and r.json()["version"] == "2.0.0" and r.json()["engine"] == "langgraph"

    def test_health_is_lightweight(self, client: TestClient) -> None:
        r = client.get("/health")
        assert r.status_code == 200 and r.json()["status"] == "healthy"

    def test_ready(self, client: TestClient) -> None:
        r = client.get("/ready")
        assert r.status_code == 200 and r.json()["status"] == "ready"

    def test_request_id_header_present(self, client: TestClient) -> None:
        assert client.get("/health").headers.get("x-request-id")

    def test_openapi_has_all_routes(self, client: TestClient) -> None:
        paths = set(client.get("/openapi.json").json()["paths"])
        expected = {
            "/api/trip/plan", "/api/trip/plan/stream", "/api/trip/health",
            "/api/poi/search", "/api/poi/detail/{poi_id}", "/api/poi/photo",
            "/api/map/poi", "/api/map/weather", "/api/map/route", "/api/map/health",
        }
        assert expected <= paths


class TestPOIRoutes:
    @respx.mock
    def test_search_returns_real_data(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/config/district").mock(return_value=resp(DISTRICT_OK))
        respx.get(f"{BASE}/v3/place/text").mock(return_value=resp(POI_OK))
        r = client.get("/api/poi/search", params={"keywords": "西湖", "city": "杭州"})
        body = r.json()
        assert r.status_code == 200 and body["success"] is True and len(body["data"]) == 2
        assert body["data"][0]["id"] == "B023B13L9M"
        assert body["data"][0]["location"]["longitude"] == pytest.approx(120.121358)

    @respx.mock
    def test_search_upstream_failure_returns_error_not_empty(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/config/district").mock(return_value=resp(DISTRICT_OK))
        respx.get(f"{BASE}/v3/place/text").mock(return_value=amap_err())
        r = client.get("/api/poi/search", params={"keywords": "西湖", "city": "杭州"})
        body = r.json()
        assert r.status_code == 502 and body["success"] is False and body["code"] == "upstream_error" and body["message"]
        assert "INVALID_USER_KEY" not in body["message"] and "/v3/place/text" not in r.text and "10001" not in r.text

    @respx.mock
    def test_detail_returns_404_when_missing(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/place/detail").mock(return_value=resp({"status": "1", "info": "OK", "infocode": "10000", "pois": []}))
        r = client.get("/api/poi/detail/NOT_EXIST")
        body = r.json()
        assert r.status_code == 404 and body["success"] is False and body["code"] == "not_found"
        assert "NOT_EXIST" in body["message"] and "request_id" in body

    def test_search_requires_keywords(self, client: TestClient) -> None:
        assert client.get("/api/poi/search", params={"city": "杭州"}).status_code == 422

    @respx.mock
    def test_photo_returns_url_when_unsplash_responds(self, client: TestClient) -> None:
        respx.get("https://api.unsplash.com/search/photos").mock(return_value=resp({
            "results": [{"urls": {"regular": "https://images.unsplash.com/photo-1.jpg", "small": "https://images.unsplash.com/photo-1-s.jpg"}}]
        }))
        r = client.get("/api/poi/photo", params={"name": "西湖"})
        assert r.status_code == 200 and r.json()["success"] is True
        assert r.json()["data"]["photo_url"] == "https://images.unsplash.com/photo-1.jpg"

    @respx.mock
    def test_photo_returns_null_when_no_match(self, client: TestClient) -> None:
        respx.get("https://api.unsplash.com/search/photos").mock(return_value=resp({"results": []}))
        r = client.get("/api/poi/photo", params={"name": "不存在的景点"})
        assert r.status_code == 200 and r.json()["data"]["photo_url"] is None


class TestMapRoutes:
    @respx.mock
    def test_poi(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/config/district").mock(return_value=resp(DISTRICT_OK))
        respx.get(f"{BASE}/v3/place/text").mock(return_value=resp(POI_OK))
        r = client.get("/api/map/poi", params={"keywords": "西湖", "city": "杭州"})
        assert r.status_code == 200 and r.json()["success"] is True

    @respx.mock
    def test_poi_rejects_unknown_city_without_hitting_place_text(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/config/district").mock(return_value=resp(DISTRICT_EMPTY))
        poi_route = respx.get(f"{BASE}/v3/place/text").mock(return_value=amap_err("USER_ABROAD_DAILY_QUERY_OVER_LIMIT", "10045"))
        r = client.get("/api/map/poi", params={"keywords": "西湖", "city": "火星不存在的城市XYZ"})
        body = r.json()
        assert r.status_code == 422 and not poi_route.called and body["success"] is False and body["code"] == "invalid_city"
        assert "10045" not in r.text and "/v3/place/text" not in r.text

    @respx.mock
    def test_weather_rejects_unknown_city_with_422(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/config/district").mock(return_value=resp(DISTRICT_EMPTY))
        r = client.get("/api/map/weather", params={"city": "火星不存在的城市XYZ"})
        body = r.json()
        assert r.status_code == 422 and body["success"] is False and body["code"] == "invalid_city" and body["message"]

    @respx.mock
    def test_weather(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/config/district").mock(return_value=resp(DISTRICT_OK))
        respx.get(f"{BASE}/v3/weather/weatherInfo").mock(return_value=resp(WEATHER_OK))
        r = client.get("/api/map/weather", params={"city": "杭州"})
        assert r.status_code == 200 and r.json()["data"][0]["day_temp"] == 20

    def test_weather_rejects_bad_days(self, client: TestClient) -> None:
        assert client.get("/api/map/weather", params={"city": "杭州", "days": 9}).status_code == 422

    @respx.mock
    def test_route(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/direction/driving").mock(return_value=route_ok("8443", "2295"))
        r = client.post("/api/map/route", json={
            "origin_longitude": 120.1, "origin_latitude": 30.2,
            "destination_longitude": 120.2, "destination_latitude": 30.3,
        })
        assert r.status_code == 200 and r.json()["data"]["duration"] == 2295

    @respx.mock
    def test_day_route(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/direction/walking").mock(return_value=route_ok("1200", "900", "120.1,30.2;120.2,30.3"))
        r = client.post("/api/map/day-route", json={"waypoints": [{"longitude": 120.1, "latitude": 30.2}, {"longitude": 120.2, "latitude": 30.3}]})
        data = r.json()["data"]
        assert r.status_code == 200 and r.json()["success"] is True
        assert data["route_type"] == "walking" and data["distance"] == pytest.approx(1200) and data["duration"] == 900
        assert data["degraded"] is False and len(data["polyline"]) == 2 and data["polyline"][0] == pytest.approx([120.1, 30.2])

    def test_day_route_rejects_single_waypoint(self, client: TestClient) -> None:
        assert client.post("/api/map/day-route", json={"waypoints": [{"longitude": 120.1, "latitude": 30.2}]}).status_code == 422

    def test_day_route_rejects_identical_waypoints(self, client: TestClient) -> None:
        r = client.post("/api/map/day-route", json={
            "waypoints": [{"longitude": 0.0, "latitude": 0.0}, {"longitude": 0.0, "latitude": 0.0}], "route_type": "walking",
        })
        body = r.json()
        assert r.status_code == 422 and body["success"] is False and body["code"] == "validation_error" and "相同" in body["message"]

    @respx.mock
    def test_day_route_unroutable_coordinates_degrades_gracefully(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/direction/walking").mock(return_value=amap_err("NO_ROADS_NEARBY", "20800"))
        r = client.post("/api/map/day-route", json={
            "waypoints": [{"longitude": 0.0, "latitude": 0.0}, {"longitude": 0.01, "latitude": 0.01}], "route_type": "walking",
        })
        body = r.json()
        assert r.status_code == 200 and body["success"] is False and body["data"] is None and "未找到可行路线" in body["message"]

    @respx.mock
    def test_day_route_upstream_failure_returns_502(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/direction/walking").mock(return_value=amap_err())
        r = client.post("/api/map/day-route", json={"waypoints": [{"longitude": 120.1, "latitude": 30.2}, {"longitude": 120.2, "latitude": 30.3}]})
        assert r.status_code == 502 and r.json()["success"] is False and r.json()["code"] == "upstream_error"

    @respx.mock
    def test_map_health_reports_degraded_on_failure(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/config/district").mock(return_value=amap_err())
        r = client.get("/api/map/health")
        assert r.status_code == 503 and r.json()["status"] != "healthy"


class TestValidation:
    def test_plan_rejects_reversed_dates(self, client: TestClient) -> None:
        assert client.post("/api/trip/plan", json={"city": "杭州", "start_date": "2026-11-05", "end_date": "2026-11-01"}).status_code == 422

    def test_plan_rejects_over_30_days(self, client: TestClient) -> None:
        assert client.post("/api/trip/plan", json={"city": "杭州", "start_date": "2026-01-01", "end_date": "2026-03-01"}).status_code == 422

    def test_plan_rejects_non_iso_date(self, client: TestClient) -> None:
        assert client.post("/api/trip/plan", json={"city": "杭州", "start_date": "2025/12/01", "end_date": "2025/12/02"}).status_code == 422

    def test_error_response_shape(self, client: TestClient) -> None:
        r = client.post("/api/trip/plan", json={"city": ""})
        body = r.json()
        assert r.status_code == 422 and body["success"] is False and body["code"] == "validation_error"
        assert isinstance(body["message"], str) and body["message"] and "detail" in body and "request_id" in body

    def test_openapi_stream_declares_sse_and_422_uses_error_response(self, client: TestClient) -> None:
        spec = client.get("/openapi.json").json()
        stream_200 = spec["paths"]["/api/trip/plan/stream"]["post"]["responses"]["200"]["content"]
        assert "text/event-stream" in stream_200 and "application/json" not in stream_200
        plan_422 = spec["paths"]["/api/trip/plan"]["post"]["responses"]["422"]
        assert plan_422["content"]["application/json"]["schema"].get("$ref", "").endswith("/ErrorResponse")

    @respx.mock
    def test_plan_rejects_unknown_city_with_422_not_502(self, client: TestClient) -> None:
        respx.get(f"{BASE}/v3/config/district").mock(return_value=resp(DISTRICT_EMPTY))
        r = client.post("/api/trip/plan", json={"city": "sample", "start_date": "2026-06-01", "end_date": "2026-06-01"})
        body = r.json()
        assert r.status_code == 422 and body["success"] is False and body["code"] == "invalid_city"
        assert "NoneType" not in body["message"] and "sample" in body["message"]


class TestRateLimitMiddleware:
    @staticmethod
    def _build_app(limit: int, group_limits: dict[str, int] | None = None) -> object:
        from fastapi import FastAPI
        from fastapi.responses import JSONResponse
        from app.api.middleware import RateLimitMiddleware

        test_app = FastAPI()

        @test_app.get("/api/probe")
        async def _probe() -> dict[str, str]: return {"ok": "1"}

        @test_app.post("/api/trip/plan")
        async def _plan(fail_422: bool = False) -> JSONResponse:
            return JSONResponse(status_code=422 if fail_422 else 200, content={"success": not fail_422, "message": "bad" if fail_422 else "ok"})

        @test_app.get("/api/map/poi")
        async def _map_poi() -> dict[str, str]: return {"ok": "1"}

        for path in ("/api/map/health", "/api/trip/health", "/health"):
            test_app.add_api_route(path, lambda: {"status": "healthy"}, methods=["GET"])

        test_app.add_middleware(RateLimitMiddleware, limit=limit, group_limits=group_limits)
        return test_app

    def test_allows_requests_under_limit(self) -> None:
        with TestClient(self._build_app(limit=3)) as c:
            assert all(c.get("/api/probe").status_code == 200 for _ in range(3))

    def test_blocks_requests_over_limit(self) -> None:
        with TestClient(self._build_app(limit=2)) as c:
            assert c.get("/api/probe").status_code == 200 and c.get("/api/probe").status_code == 200
            r = c.get("/api/probe")
            body = r.json()
            assert r.status_code == 429 and body["success"] is False and body["code"] == "rate_limited" and "每分钟最多 2 次" in body["message"]

    def test_returns_retry_after_header(self) -> None:
        with TestClient(self._build_app(limit=1)) as c:
            assert c.get("/api/probe").status_code == 200
            r = c.get("/api/probe")
            assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1

    def test_does_not_throttle_health_probe(self) -> None:
        with TestClient(self._build_app(limit=1)) as c:
            assert c.get("/api/probe").status_code == 200 and c.get("/api/probe").status_code == 429
            for _ in range(5):
                assert all(c.get(p).status_code == 200 for p in ("/health", "/api/map/health", "/api/trip/health"))

    def test_isolates_buckets_across_groups_and_refunds_plan_422(self) -> None:
        with TestClient(self._build_app(limit=1, group_limits={"trip_plan": 1, "map": 3})) as c:
            assert all(c.post("/api/trip/plan?fail_422=true").status_code == 422 for _ in range(3))
            assert c.post("/api/trip/plan").status_code == 200 and c.post("/api/trip/plan").status_code == 429
            assert all(c.get("/api/map/poi").status_code == 200 for _ in range(3))
            assert c.get("/api/map/poi").status_code == 429
            assert c.get("/api/map/health").status_code == 200 and c.get("/api/trip/health").status_code == 200

    def test_limit_zero_disables_middleware(self) -> None:
        with TestClient(self._build_app(limit=0)) as c:
            assert all(c.get("/api/probe").status_code == 200 for _ in range(10))
