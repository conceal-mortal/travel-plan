"""高德 REST 客户端测试（respx 拦截 HTTP，验证解析、路线、缓存与错误处理）。"""

from __future__ import annotations

import asyncio

import httpx
import pytest
import respx

from app.core.errors import InvalidCityError, UpstreamError, UpstreamTimeoutError, ValidationError
from app.models.schemas import Location
from app.services.amap_service import AmapClient, _join_polylines, _parse_polyline
from tests._fixtures import BASE, DISTRICT_EMPTY, DISTRICT_OK, POI_OK, WEATHER_OK, amap_err, resp, route_ok

P1, P2, P3 = Location(longitude=120.1, latitude=30.2), Location(longitude=120.2, latitude=30.3), Location(longitude=120.3, latitude=30.4)


@pytest.fixture
async def client() -> AmapClient:
    c = AmapClient(api_key="test-key", min_interval=0, max_retries=1, retry_backoff=0)
    await c.start()
    yield c
    await c.close()


class TestSuccessParsing:
    @respx.mock
    async def test_search_poi_parses_real_fields(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/place/text").mock(return_value=resp(POI_OK))
        pois = await client.search_poi("西湖", "杭州")
        assert len(pois) == 2
        first = pois[0]
        assert (first.id, first.name) == ("B023B13L9M", "杭州西湖风景名胜区")
        assert first.location.longitude == pytest.approx(120.121358)
        assert first.location.latitude == pytest.approx(30.222692)
        assert first.rating == pytest.approx(4.7)
        assert first.cost is None and first.tel is None and first.photos == ["https://img.example/x.jpg"]

    @respx.mock
    async def test_search_poi_normalizes_empty_address(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/place/text").mock(return_value=resp(POI_OK))
        pois = await client.search_poi("西湖", "杭州")
        assert pois[1].address == "" and pois[1].rating is None

    @respx.mock
    async def test_skips_pois_without_location(self, client: AmapClient) -> None:
        payload = {"status": "1", "info": "OK", "infocode": "10000", "pois": [
            {"id": "X", "name": "无坐标", "location": []}, {"id": "Y", "name": "有坐标", "location": "120.1,30.2"},
        ]}
        respx.get(f"{BASE}/v3/place/text").mock(return_value=resp(payload))
        assert [p.id for p in await client.search_poi("x", "杭州")] == ["Y"]

    @respx.mock
    async def test_search_attractions_does_not_send_types(self, client: AmapClient) -> None:
        route = respx.get(f"{BASE}/v3/place/text").mock(return_value=resp(POI_OK))
        await client.search_attractions("杭州", "博物馆")
        sent = route.calls.last.request.url.params
        assert "types" not in sent or sent["types"] == ""

    @respx.mock
    async def test_search_attractions_filters_out_restaurants(self, client: AmapClient) -> None:
        payload = {"status": "1", "info": "OK", "infocode": "10000", "pois": [
            {"id": "A1", "name": "交子金融博物馆", "type": "科教文化服务;博物馆;博物馆", "location": "104.076625,30.582839"},
            {"id": "A2", "name": "某火锅店", "type": "餐饮服务;中餐厅;火锅店", "location": "104.080000,30.650000"},
            {"id": "A3", "name": "某条路", "type": "地名地址信息;交通地名;道路名", "location": "104.070000,30.640000"},
        ]}
        respx.get(f"{BASE}/v3/place/text").mock(return_value=resp(payload))
        assert [p.id for p in await client.search_attractions("成都", "博物馆")] == ["A1"]

    @respx.mock
    async def test_search_attractions_respects_limit(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/place/text").mock(return_value=resp(POI_OK))
        assert len(await client.search_attractions("杭州", "西湖", limit=1)) == 1

    @respx.mock
    async def test_resolve_city_returns_adcode_and_caches(self, client: AmapClient) -> None:
        route = respx.get(f"{BASE}/v3/config/district").mock(return_value=resp(DISTRICT_OK))
        adcode, citycode, center = await client.resolve_city("杭州")
        assert (adcode, citycode) == ("330100", "0571") and center is not None
        assert center.longitude == pytest.approx(120.209903)
        await client.resolve_city("杭州")
        assert route.call_count == 1

    @respx.mock
    async def test_get_weather_uses_adcode(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/config/district").mock(return_value=resp(DISTRICT_OK))
        weather_route = respx.get(f"{BASE}/v3/weather/weatherInfo").mock(return_value=resp(WEATHER_OK))
        weather = await client.get_weather("杭州")
        assert len(weather) == 2 and weather[0].date == "2026-11-01"
        assert (weather[0].day_temp, weather[0].night_temp, weather[0].wind_direction) == (20, 12, "西南")
        assert weather_route.calls[0].request.url.params["city"] == "330100"

    @respx.mock
    async def test_plan_route_driving(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/direction/driving").mock(return_value=route_ok("8443", "2295"))
        info = await client.plan_route(P1, P2)
        assert info is not None and info.distance == pytest.approx(8443) and info.duration == 2295
        assert "8.4 公里" in info.description

    @respx.mock
    async def test_plan_route_bicycling_uses_v4_path(self, client: AmapClient) -> None:
        route = respx.get(f"{BASE}/v4/direction/bicycling").mock(
            return_value=resp({"errcode": 0, "data": {"paths": [{"distance": 1000, "duration": 300}]}})
        )
        info = await client.plan_route(P1, P2, route_type="bicycling")
        assert route.called and info is not None and info.route_type == "bicycling"


class TestDayRoute:
    @respx.mock
    async def test_plan_route_returns_polyline(self, client: AmapClient) -> None:
        route = respx.get(f"{BASE}/v3/direction/walking").mock(return_value=route_ok(
            "1000", "600", steps=[{"polyline": "120.1,30.2;120.11,30.21"}, {"polyline": "120.11,30.21;120.12,30.22"}]
        ))
        info = await client.plan_route(P1, Location(longitude=120.12, latitude=30.22), route_type="walking")
        assert info is not None
        assert info.polyline == [(120.1, 30.2), (120.11, 30.21), (120.12, 30.22)]
        assert route.calls[0].request.url.params["extensions"] == "all"

    @respx.mock
    async def test_plan_day_route_merges_segments(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/direction/walking").mock(side_effect=[
            route_ok("500", "300", "120.1,30.2;120.2,30.3"),
            route_ok("500", "300", "120.2,30.3;120.3,30.4"),
        ])
        day = await client.plan_day_route([P1, P2, P3], route_type="walking")
        assert day is not None and day.route_type == "walking" and len(day.segments) == 2
        assert day.distance == pytest.approx(1000) and day.duration == 600 and day.degraded is False
        assert "步行" in day.description and day.polyline == [(120.1, 30.2), (120.2, 30.3), (120.3, 30.4)]

    @respx.mock
    async def test_plan_day_route_degrades_when_one_segment_fails(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/direction/walking").side_effect = [
            route_ok("500", "300", "120.1,30.2;120.2,30.3"),
            amap_err("NO_ROADS_NEARBY", "20800"),
        ]
        day = await client.plan_day_route([P1, P2, P3], route_type="walking")
        assert day is not None and day.degraded is True and len(day.segments) == 1
        assert "1 段未能规划" in day.description

    @respx.mock
    async def test_plan_day_route_degrades_to_none_when_all_segments_unroutable(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/direction/walking").mock(return_value=amap_err("NO_ROADS_NEARBY", "20800"))
        assert await client.plan_day_route([Location(longitude=0.0, latitude=0.0), Location(longitude=0.01, latitude=0.01)], route_type="walking") is None

    @respx.mock
    async def test_plan_day_route_raises_when_all_segments_fail_upstream(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/direction/walking").mock(return_value=amap_err())
        with pytest.raises(UpstreamError) as exc:
            await client.plan_day_route([P1, P2], route_type="walking")
        assert "所有分段" in str(exc.value)

    @respx.mock
    async def test_plan_day_route_caches_repeated_segments(self, client: AmapClient) -> None:
        route = respx.get(f"{BASE}/v3/direction/walking").mock(return_value=route_ok("500", "300", "120.1,30.2;120.2,30.3"))
        await client.plan_day_route([P1, P2], route_type="walking")
        first_calls = route.call_count
        await client.plan_day_route([P1, P2], route_type="walking")
        assert route.call_count == first_calls

    async def test_plan_day_route_rejects_single_waypoint(self, client: AmapClient) -> None:
        with pytest.raises(ValidationError):
            await client.plan_day_route([P1], route_type="walking")

    def test_parse_polyline_skips_invalid_points(self) -> None:
        assert _parse_polyline("120.1,30.2;bad;120.2,30.3;999,999") == [(120.1, 30.2), (120.2, 30.3)]
        assert _parse_polyline([]) == [] and _parse_polyline("") == []

    def test_join_polylines_dedupes_seam(self) -> None:
        assert _join_polylines([[(1.0, 1.0), (2.0, 2.0)], [(2.0, 2.0), (3.0, 3.0)]]) == [(1.0, 1.0), (2.0, 2.0), (3.0, 3.0)]


class TestErrorHandling:
    @respx.mock
    async def test_raises_on_status_zero(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/place/text").mock(return_value=amap_err())
        with pytest.raises(UpstreamError) as exc:
            await client.search_poi("西湖", "杭州")
        assert "INVALID_USER_KEY" not in exc.value.message and "/v3/place/text" not in exc.value.message
        assert exc.value.detail is None
        assert exc.value.internal_detail["infocode"] == "10001" and exc.value.internal_detail["path"] == "/v3/place/text"

    @respx.mock
    async def test_retries_rate_limit_then_succeeds(self) -> None:
        async with AmapClient(api_key="k", min_interval=0, max_retries=2, retry_backoff=0) as c:
            route = respx.get(f"{BASE}/v3/place/text")
            route.side_effect = [amap_err("CUQPS_HAS_EXCEEDED_THE_LIMIT", "CUQPS_HAS_EXCEEDED_THE_LIMIT"), resp(POI_OK)]
            assert len(await c.search_poi("西湖", "杭州")) == 2 and route.call_count == 2

    @respx.mock
    async def test_gives_up_after_max_retries_on_rate_limit(self) -> None:
        async with AmapClient(api_key="k", min_interval=0, max_retries=1, retry_backoff=0) as c:
            respx.get(f"{BASE}/v3/place/text").mock(return_value=amap_err("CUQPS_HAS_EXCEEDED_THE_LIMIT", "CUQPS_HAS_EXCEEDED_THE_LIMIT"))
            with pytest.raises(UpstreamError):
                await c.search_poi("西湖", "杭州")

    @respx.mock
    async def test_raises_timeout_error(self) -> None:
        async with AmapClient(api_key="k", min_interval=0, max_retries=0) as c:
            respx.get(f"{BASE}/v3/place/text").mock(side_effect=httpx.TimeoutException("boom"))
            with pytest.raises(UpstreamTimeoutError):
                await c.search_poi("西湖", "杭州")

    @respx.mock
    async def test_raises_on_http_500(self) -> None:
        async with AmapClient(api_key="k", min_interval=0, max_retries=0) as c:
            respx.get(f"{BASE}/v3/place/text").mock(return_value=httpx.Response(500, text="server error"))
            with pytest.raises(UpstreamError):
                await c.search_poi("西湖", "杭州")

    async def test_raises_when_api_key_missing(self) -> None:
        async with AmapClient(api_key="", min_interval=0) as c:
            with pytest.raises(UpstreamError) as exc:
                await c.search_poi("西湖", "杭州")
            assert "密钥配置" in exc.value.message and exc.value.detail is None
            assert exc.value.internal_detail["missing"] == "AMAP_API_KEY"

    @respx.mock
    async def test_unknown_city_raises(self, client: AmapClient) -> None:
        respx.get(f"{BASE}/v3/config/district").mock(return_value=resp(DISTRICT_EMPTY))
        with pytest.raises(InvalidCityError) as exc:
            await client.resolve_city("不存在的地方")
        assert exc.value.status_code == 422 and "无法解析城市" in str(exc.value)

    @respx.mock
    async def test_poi_and_weather_caches_coalesce_concurrent_calls(self, client: AmapClient) -> None:
        district_route = respx.get(f"{BASE}/v3/config/district").mock(return_value=resp(DISTRICT_OK))
        poi_route = respx.get(f"{BASE}/v3/place/text").mock(return_value=resp(POI_OK))
        weather_route = respx.get(f"{BASE}/v3/weather/weatherInfo").mock(return_value=resp(WEATHER_OK))
        res_pois = await asyncio.gather(*(client.search_poi("西湖", "杭州") for _ in range(5)))
        assert all(len(r) == 2 for r in res_pois) and poi_route.call_count == 1
        w1, w2 = await client.get_weather("杭州"), await client.get_weather("杭州")
        assert len(w1) == len(w2) == 2 and district_route.call_count == 1 and weather_route.call_count == 1
