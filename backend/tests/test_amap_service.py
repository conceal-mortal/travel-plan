"""高德 REST 客户端测试（用 respx 拦截 HTTP，不消耗真实配额）。

重点验证原实现最严重的问题：上游出错时**不能**返回空列表伪装成功。
"""

from __future__ import annotations

import httpx
import pytest
import respx

from app.core.errors import (
    InvalidCityError,
    UpstreamError,
    UpstreamTimeoutError,
    ValidationError,
)
from app.services.amap_service import (
    AmapClient,
    _join_polylines,
    _parse_polyline,
)

BASE = "https://restapi.amap.com"

DISTRICT_OK = {
    "status": "1",
    "info": "OK",
    "infocode": "10000",
    "districts": [
        {
            "adcode": "330100",
            "citycode": "0571",
            "center": "120.209903,30.246566",
            "level": "city",
        }
    ],
}

POI_OK = {
    "status": "1",
    "info": "OK",
    "infocode": "10000",
    "count": "2",
    "pois": [
        {
            "id": "B023B13L9M",
            "name": "杭州西湖风景名胜区",
            "type": "风景名胜;公园广场;公园",
            "address": "龙井路1号",
            "location": "120.121358,30.222692",
            "tel": [],
            "biz_ext": {"rating": "4.7", "cost": []},
            "photos": [{"url": "https://img.example/x.jpg"}],
        },
        {
            "id": "B0FFH",
            "name": "断桥残雪",
            "type": "风景名胜",
            "address": [],
            "location": "120.147,30.259",
            "tel": "0571-1234",
            "biz_ext": {"rating": [], "cost": "0"},
            "photos": [],
        },
    ],
}

WEATHER_OK = {
    "status": "1",
    "info": "OK",
    "infocode": "10000",
    "forecasts": [
        {
            "city": "杭州市",
            "casts": [
                {
                    "date": "2026-11-01",
                    "dayweather": "多云",
                    "nightweather": "晴",
                    "daytemp": "20",
                    "nighttemp": "12",
                    "daywind": "西南",
                    "daypower": "1-3",
                },
                {
                    "date": "2026-11-02",
                    "dayweather": "晴",
                    "nightweather": "晴",
                    "daytemp": "22",
                    "nighttemp": "14",
                    "daywind": "南",
                    "daypower": "1-3",
                },
            ],
        }
    ],
}


@pytest.fixture
async def client() -> AmapClient:
    """低限速间隔的客户端，避免测试里被 sleep 拖慢。"""
    c = AmapClient(api_key="test-key", min_interval=0, max_retries=1)
    await c.start()
    yield c
    await c.close()


class TestSuccessParsing:
    @respx.mock
    async def test_search_poi_parses_real_fields(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/place/text").mock(
            return_value=httpx.Response(200, json=POI_OK)
        )
        pois = await client.search_poi("西湖", "杭州")

        assert len(pois) == 2
        first = pois[0]
        assert first.id == "B023B13L9M"
        assert first.name == "杭州西湖风景名胜区"
        assert first.location.longitude == pytest.approx(120.121358)
        assert first.location.latitude == pytest.approx(30.222692)
        assert first.rating == pytest.approx(4.7)
        # 高德把缺失值返回成 []，必须归一化成 None 而不是 0.0
        assert first.cost is None
        assert first.tel is None
        assert first.photos == ["https://img.example/x.jpg"]

    @respx.mock
    async def test_search_poi_normalizes_empty_address(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/place/text").mock(
            return_value=httpx.Response(200, json=POI_OK)
        )
        pois = await client.search_poi("西湖", "杭州")
        assert pois[1].address == ""
        assert pois[1].rating is None

    @respx.mock
    async def test_skips_pois_without_location(self, client: AmapClient) -> None:
        payload = {
            "status": "1",
            "info": "OK",
            "infocode": "10000",
            "pois": [
                {"id": "X", "name": "无坐标", "location": []},
                {"id": "Y", "name": "有坐标", "location": "120.1,30.2"},
            ],
        }
        respx.get(f"{BASE}/v3/place/text").mock(
            return_value=httpx.Response(200, json=payload)
        )
        pois = await client.search_poi("x", "杭州")
        assert [p.id for p in pois] == ["Y"]

    @respx.mock
    async def test_search_attractions_does_not_send_types(
        self, client: AmapClient
    ) -> None:
        """回归：景点检索不能带 types。

        高德在 keywords 与 types 同时出现时会忽略关键词语义，只按类型返回
        周边 POI。实测 ``keywords=博物馆&types=110000`` 返回的是公园，
        不带 types 才返回真正的博物馆。
        """
        route = respx.get(f"{BASE}/v3/place/text").mock(
            return_value=httpx.Response(200, json=POI_OK)
        )
        await client.search_attractions("杭州", "博物馆")

        sent = route.calls.last.request.url.params
        assert "types" not in sent or sent["types"] == ""

    @respx.mock
    async def test_search_attractions_filters_out_restaurants(
        self, client: AmapClient
    ) -> None:
        """回归：餐饮 POI 不该被当成景点返回。"""
        payload = {
            "status": "1",
            "info": "OK",
            "infocode": "10000",
            "pois": [
                {
                    "id": "A1",
                    "name": "交子金融博物馆",
                    "type": "科教文化服务;博物馆;博物馆",
                    "location": "104.076625,30.582839",
                },
                {
                    "id": "A2",
                    "name": "某火锅店",
                    "type": "餐饮服务;中餐厅;火锅店",
                    "location": "104.080000,30.650000",
                },
                {
                    "id": "A3",
                    "name": "某条路",
                    "type": "地名地址信息;交通地名;道路名",
                    "location": "104.070000,30.640000",
                },
            ],
        }
        respx.get(f"{BASE}/v3/place/text").mock(
            return_value=httpx.Response(200, json=payload)
        )
        pois = await client.search_attractions("成都", "博物馆")

        assert [p.id for p in pois] == ["A1"]

    @respx.mock
    async def test_search_attractions_respects_limit(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/place/text").mock(
            return_value=httpx.Response(200, json=POI_OK)
        )
        pois = await client.search_attractions("杭州", "西湖", limit=1)
        assert len(pois) == 1

    @respx.mock
    async def test_resolve_city_returns_adcode_and_caches(
        self, client: AmapClient
    ) -> None:
        route = respx.get(f"{BASE}/v3/config/district").mock(
            return_value=httpx.Response(200, json=DISTRICT_OK)
        )
        adcode, citycode, center = await client.resolve_city("杭州")
        assert adcode == "330100"
        assert citycode == "0571"
        assert center is not None
        assert center.longitude == pytest.approx(120.209903)

        # 第二次应命中缓存，不再发请求
        await client.resolve_city("杭州")
        assert route.call_count == 1

    @respx.mock
    async def test_get_weather_uses_adcode(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/config/district").mock(
            return_value=httpx.Response(200, json=DISTRICT_OK)
        )
        weather_route = respx.get(f"{BASE}/v3/weather/weatherInfo").mock(
            return_value=httpx.Response(200, json=WEATHER_OK)
        )
        weather = await client.get_weather("杭州")

        assert len(weather) == 2
        assert weather[0].date == "2026-11-01"
        assert weather[0].day_temp == 20
        assert weather[0].night_temp == 12
        assert weather[0].wind_direction == "西南"
        # 关键：city 参数必须是 adcode 而不是城市名
        sent = weather_route.calls[0].request.url.params
        assert sent["city"] == "330100"

    @respx.mock
    async def test_plan_route_driving(self, client: AmapClient) -> None:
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
        from app.models.schemas import Location

        info = await client.plan_route(
            Location(longitude=120.1, latitude=30.2),
            Location(longitude=120.2, latitude=30.3),
        )
        assert info is not None
        assert info.distance == pytest.approx(8443)
        assert info.duration == 2295
        assert "8.4 公里" in info.description

    @respx.mock
    async def test_plan_route_bicycling_uses_v4_path(self, client: AmapClient) -> None:
        route = respx.get(f"{BASE}/v4/direction/bicycling").mock(
            return_value=httpx.Response(
                200,
                json={
                    "errcode": 0,
                    "data": {"paths": [{"distance": 1000, "duration": 300}]},
                },
            )
        )
        from app.models.schemas import Location

        info = await client.plan_route(
            Location(longitude=120.1, latitude=30.2),
            Location(longitude=120.2, latitude=30.3),
            route_type="bicycling",
        )
        assert route.called
        assert info is not None
        assert info.route_type == "bicycling"


class TestDayRoute:
    """按天路线：polyline 解析、分段合并、降级与缓存。"""

    @respx.mock
    async def test_plan_route_returns_polyline(self, client: AmapClient) -> None:
        """extensions=all 后 steps[].polyline 必须被展开成坐标点。"""
        route = respx.get(f"{BASE}/v3/direction/walking").mock(
            return_value=httpx.Response(
                200,
                json={
                    "status": "1",
                    "info": "OK",
                    "infocode": "10000",
                    "route": {
                        "paths": [
                            {
                                "distance": "1000",
                                "duration": "600",
                                "steps": [
                                    {"polyline": "120.1,30.2;120.11,30.21"},
                                    {"polyline": "120.11,30.21;120.12,30.22"},
                                ],
                            }
                        ]
                    },
                },
            )
        )
        from app.models.schemas import Location

        info = await client.plan_route(
            Location(longitude=120.1, latitude=30.2),
            Location(longitude=120.12, latitude=30.22),
            route_type="walking",
        )
        assert info is not None
        # 相邻段接缝点去重：3 个点而不是 4 个
        assert info.polyline == [
            (120.1, 30.2),
            (120.11, 30.21),
            (120.12, 30.22),
        ]
        # extensions=all 必须发出，否则拿不到 polyline
        assert route.calls[0].request.url.params["extensions"] == "all"

    @respx.mock
    async def test_plan_day_route_merges_segments(self, client: AmapClient) -> None:
        def _payload(distance: str, duration: str, polyline: str) -> dict:
            return {
                "status": "1",
                "info": "OK",
                "infocode": "10000",
                "route": {
                    "paths": [
                        {
                            "distance": distance,
                            "duration": duration,
                            "steps": [{"polyline": polyline}],
                        }
                    ]
                },
            }

        # 两段必须返回不同 polyline，否则测不出"首尾相接"
        respx.get(f"{BASE}/v3/direction/walking").mock(
            side_effect=[
                httpx.Response(200, json=_payload("500", "300", "120.1,30.2;120.2,30.3")),
                httpx.Response(200, json=_payload("500", "300", "120.2,30.3;120.3,30.4")),
            ]
        )
        from app.models.schemas import Location

        waypoints = [
            Location(longitude=120.1, latitude=30.2),
            Location(longitude=120.2, latitude=30.3),
            Location(longitude=120.3, latitude=30.4),
        ]
        day = await client.plan_day_route(waypoints, route_type="walking")

        assert day.route_type == "walking"
        assert len(day.segments) == 2
        assert day.distance == pytest.approx(1000)
        assert day.duration == 600
        assert day.degraded is False
        assert "步行" in day.description
        # 两段接缝点 (120.2,30.3) 去重后是 3 个点
        assert day.polyline == [
            (120.1, 30.2),
            (120.2, 30.3),
            (120.3, 30.4),
        ]

    @respx.mock
    async def test_plan_day_route_degrades_when_one_segment_fails(
        self, client: AmapClient
    ) -> None:
        """单段失败不能让整天路线消失。"""
        route = respx.get(f"{BASE}/v3/direction/walking")
        route.side_effect = [
            httpx.Response(
                200,
                json={
                    "status": "1",
                    "info": "OK",
                    "infocode": "10000",
                    "route": {
                        "paths": [
                            {
                                "distance": "500",
                                "duration": "300",
                                "steps": [{"polyline": "120.1,30.2;120.2,30.3"}],
                            }
                        ]
                    },
                },
            ),
            httpx.Response(
                200,
                json={
                    "status": "0",
                    "info": "NO_ROADS_NEARBY",
                    "infocode": "20800",
                },
            ),
        ]
        from app.models.schemas import Location

        day = await client.plan_day_route(
            [
                Location(longitude=120.1, latitude=30.2),
                Location(longitude=120.2, latitude=30.3),
                Location(longitude=120.3, latitude=30.4),
            ],
            route_type="walking",
        )
        assert day.degraded is True
        assert len(day.segments) == 1
        assert "1 段未能规划" in day.description

    @respx.mock
    async def test_plan_day_route_degrades_to_none_when_all_segments_unroutable(
        self, client: AmapClient
    ) -> None:
        """所有分段均因周边无道路无解时，返回 None 做业务降级（不报 502）。"""
        respx.get(f"{BASE}/v3/direction/walking").mock(
            return_value=httpx.Response(
                200,
                json={"status": "0", "info": "NO_ROADS_NEARBY", "infocode": "20800"},
            )
        )
        from app.models.schemas import Location

        day = await client.plan_day_route(
            [
                Location(longitude=0.0, latitude=0.0),
                Location(longitude=0.01, latitude=0.01),
            ],
            route_type="walking",
        )
        assert day is None

    @respx.mock
    async def test_plan_day_route_raises_when_all_segments_fail_upstream(
        self, client: AmapClient
    ) -> None:
        """所有分段均因上游鉴权/服务异常失败时，必须抛 UpstreamError（502）。"""
        respx.get(f"{BASE}/v3/direction/walking").mock(
            return_value=httpx.Response(
                200,
                json={"status": "0", "info": "INVALID_USER_KEY", "infocode": "10001"},
            )
        )
        from app.models.schemas import Location

        with pytest.raises(UpstreamError) as exc:
            await client.plan_day_route(
                [
                    Location(longitude=120.1, latitude=30.2),
                    Location(longitude=120.2, latitude=30.3),
                ],
                route_type="walking",
            )
        assert "所有分段" in str(exc.value)

    @respx.mock
    async def test_plan_day_route_caches_repeated_segments(
        self, client: AmapClient
    ) -> None:
        """前端来回切天会重复请求同一批坐标，缓存必须命中。"""
        route = respx.get(f"{BASE}/v3/direction/walking").mock(
            return_value=httpx.Response(
                200,
                json={
                    "status": "1",
                    "info": "OK",
                    "infocode": "10000",
                    "route": {
                        "paths": [
                            {
                                "distance": "500",
                                "duration": "300",
                                "steps": [{"polyline": "120.1,30.2;120.2,30.3"}],
                            }
                        ]
                    },
                },
            )
        )
        from app.models.schemas import Location

        waypoints = [
            Location(longitude=120.1, latitude=30.2),
            Location(longitude=120.2, latitude=30.3),
        ]
        await client.plan_day_route(waypoints, route_type="walking")
        first_calls = route.call_count
        await client.plan_day_route(waypoints, route_type="walking")
        assert route.call_count == first_calls

    async def test_plan_day_route_rejects_single_waypoint(
        self, client: AmapClient
    ) -> None:
        from app.models.schemas import Location

        with pytest.raises(ValidationError):
            await client.plan_day_route(
                [Location(longitude=120.1, latitude=30.2)], route_type="walking"
            )

    def test_parse_polyline_skips_invalid_points(self) -> None:
        assert _parse_polyline("120.1,30.2;bad;120.2,30.3;999,999") == [
            (120.1, 30.2),
            (120.2, 30.3),
        ]
        assert _parse_polyline([]) == []
        assert _parse_polyline("") == []

    def test_join_polylines_dedupes_seam(self) -> None:
        merged = _join_polylines(
            [[(1.0, 1.0), (2.0, 2.0)], [(2.0, 2.0), (3.0, 3.0)]]
        )
        assert merged == [(1.0, 1.0), (2.0, 2.0), (3.0, 3.0)]


class TestErrorHandling:
    """核心回归：上游失败必须抛错，绝不返回空列表伪装成功。"""

    @respx.mock
    async def test_raises_on_status_zero(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/place/text").mock(
            return_value=httpx.Response(
                200,
                json={
                    "status": "0",
                    "info": "INVALID_USER_KEY",
                    "infocode": "10001",
                },
            )
        )
        with pytest.raises(UpstreamError) as exc:
            await client.search_poi("西湖", "杭州")
        # 客户端消息与 detail 必须脱敏，不得泄露高德原始错误码或内部路径
        assert "INVALID_USER_KEY" not in exc.value.message
        assert "/v3/place/text" not in exc.value.message
        assert exc.value.detail is None
        assert exc.value.internal_detail["infocode"] == "10001"
        assert exc.value.internal_detail["path"] == "/v3/place/text"

    @respx.mock
    async def test_retries_rate_limit_then_succeeds(self) -> None:
        c = AmapClient(api_key="k", min_interval=0, max_retries=2)
        await c.start()
        try:
            route = respx.get(f"{BASE}/v3/place/text")
            route.side_effect = [
                httpx.Response(
                    200,
                    json={
                        "status": "0",
                        "info": "CUQPS_HAS_EXCEEDED_THE_LIMIT",
                        "infocode": "CUQPS_HAS_EXCEEDED_THE_LIMIT",
                    },
                ),
                httpx.Response(200, json=POI_OK),
            ]
            pois = await c.search_poi("西湖", "杭州")
            assert len(pois) == 2
            assert route.call_count == 2
        finally:
            await c.close()

    @respx.mock
    async def test_gives_up_after_max_retries_on_rate_limit(self) -> None:
        c = AmapClient(api_key="k", min_interval=0, max_retries=1)
        await c.start()
        try:
            respx.get(f"{BASE}/v3/place/text").mock(
                return_value=httpx.Response(
                    200,
                    json={
                        "status": "0",
                        "info": "CUQPS_HAS_EXCEEDED_THE_LIMIT",
                        "infocode": "CUQPS_HAS_EXCEEDED_THE_LIMIT",
                    },
                )
            )
            with pytest.raises(UpstreamError):
                await c.search_poi("西湖", "杭州")
        finally:
            await c.close()

    @respx.mock
    async def test_raises_timeout_error(self) -> None:
        c = AmapClient(api_key="k", min_interval=0, max_retries=0)
        await c.start()
        try:
            respx.get(f"{BASE}/v3/place/text").mock(
                side_effect=httpx.TimeoutException("boom")
            )
            with pytest.raises(UpstreamTimeoutError):
                await c.search_poi("西湖", "杭州")
        finally:
            await c.close()

    @respx.mock
    async def test_raises_on_http_500(self) -> None:
        c = AmapClient(api_key="k", min_interval=0, max_retries=0)
        await c.start()
        try:
            respx.get(f"{BASE}/v3/place/text").mock(
                return_value=httpx.Response(500, text="server error")
            )
            with pytest.raises(UpstreamError):
                await c.search_poi("西湖", "杭州")
        finally:
            await c.close()

    async def test_raises_when_api_key_missing(self) -> None:
        c = AmapClient(api_key="", min_interval=0)
        try:
            with pytest.raises(UpstreamError) as exc:
                await c.search_poi("西湖", "杭州")
            assert "密钥配置" in exc.value.message
            assert exc.value.detail is None
            assert exc.value.internal_detail["missing"] == "AMAP_API_KEY"
        finally:
            await c.close()

    @respx.mock
    async def test_unknown_city_raises(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/config/district").mock(
            return_value=httpx.Response(
                200,
                json={"status": "1", "info": "OK", "infocode": "10000", "districts": []},
            )
        )
        with pytest.raises(InvalidCityError) as exc:
            await client.resolve_city("不存在的地方")
        assert exc.value.status_code == 422
        assert "无法解析城市" in str(exc.value)
