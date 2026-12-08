"""数据模型校验测试。"""

from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from app.models.schemas import TripRequest, WeatherInfo


class TestTripRequest:
    def test_accepts_valid_range(self) -> None:
        req = TripRequest(
            city="杭州", start_date="2026-11-01", end_date="2026-11-03"
        )
        assert req.travel_days == 3
        assert req.date_list == [
            date(2026, 11, 1),
            date(2026, 11, 2),
            date(2026, 11, 3),
        ]

    def test_rejects_reversed_dates(self) -> None:
        with pytest.raises(ValidationError) as exc:
            TripRequest(city="杭州", start_date="2026-11-03", end_date="2026-11-01")
        assert "结束日期不能早于开始日期" in str(exc.value)

    def test_rejects_over_30_days(self) -> None:
        with pytest.raises(ValidationError) as exc:
            TripRequest(city="杭州", start_date="2026-01-01", end_date="2026-02-15")
        assert "不能超过 30 天" in str(exc.value)

    def test_rejects_non_iso_date(self) -> None:
        """旧版用裸 str，会接受 "2025/12/01"；现在必须是 date 类型。"""
        with pytest.raises(ValidationError):
            TripRequest(city="杭州", start_date="2025/12/01", end_date="2025/12/02")

    def test_strips_whitespace(self) -> None:
        req = TripRequest(
            city="  杭州  ", start_date="2026-11-01", end_date="2026-11-02"
        )
        assert req.city == "杭州"

    def test_normalizes_comma_string_preferences(self) -> None:
        req = TripRequest(
            city="杭州",
            start_date="2026-11-01",
            end_date="2026-11-02",
            preferences="历史文化, 美食",
        )
        assert req.preferences == ["历史文化", "美食"]

    def test_empty_preferences_default_to_empty_list(self) -> None:
        req = TripRequest(
            city="杭州", start_date="2026-11-01", end_date="2026-11-02"
        )
        assert req.preferences == []

    def test_rejects_blank_city(self) -> None:
        with pytest.raises(ValidationError):
            TripRequest(city="", start_date="2026-11-01", end_date="2026-11-02")


class TestWeatherInfo:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [("25", 25), ("25°C", 25), ("25℃", 25), ("25°", 25), (25, 25)],
    )
    def test_parses_temperature_variants(self, raw: object, expected: int) -> None:
        w = WeatherInfo(date="2026-11-01", day_temp=raw)  # type: ignore[arg-type]
        assert w.day_temp == expected

    def test_blank_temperature_becomes_zero(self) -> None:
        w = WeatherInfo(date="2026-11-01", day_temp="")
        assert w.day_temp == 0

    def test_rejects_negative_ge_zero_fields(self) -> None:
        from app.models.schemas import Budget

        with pytest.raises(ValidationError):
            Budget(total=-1)


class TestAttraction:
    def test_rejects_out_of_range_visit_duration(self) -> None:
        from app.models.schemas import Attraction, Location

        with pytest.raises(ValidationError):
            Attraction(
                name="x",
                location=Location(longitude=1, latitude=1),
                visit_duration=5,  # ge=10
            )

    def test_rejects_negative_ticket_price(self) -> None:
        from app.models.schemas import Attraction, Location

        with pytest.raises(ValidationError):
            Attraction(
                name="x",
                location=Location(longitude=1, latitude=1),
                ticket_price=-1,
            )


class TestPOIInfoClassification:
    """POI 分类判定。

    回归背景：高德 ``type`` 是多级分号串，旧实现不做区分，导致行程里
    出现「XX 火锅店」这类餐饮 POI 被当成景点。
    """

    def _poi(self, type_: str) -> object:
        from app.models.schemas import Location, POIInfo

        return POIInfo(
            id="B1", name="某地", type=type_, location=Location(longitude=1, latitude=1)
        )

    @pytest.mark.parametrize(
        ("raw_type", "expected"),
        [
            ("风景名胜;风景名胜;国家级景点", "风景名胜"),
            ("科教文化服务;博物馆;博物馆", "科教文化服务"),
            ("购物服务;特色商业街;步行街", "购物服务"),
            ("餐饮服务;中餐厅;火锅店", "餐饮服务"),
            ("", ""),
        ],
    )
    def test_top_category(self, raw_type: str, expected: str) -> None:
        assert self._poi(raw_type).top_category == expected  # type: ignore[attr-defined]

    @pytest.mark.parametrize(
        ("raw_type", "expected"),
        [
            ("风景名胜;公园广场;公园", True),
            ("科教文化服务;博物馆;博物馆", True),
            ("购物服务;特色商业街;步行街", True),
            ("体育休闲服务;娱乐场所;酒吧", True),
            ("餐饮服务;中餐厅;火锅店", False),
            ("餐饮服务;茶艺馆;茶艺馆", False),
            ("地名地址信息;交通地名;道路名", False),
            ("商务住宅;产业园区;产业园区", False),
            ("住宿服务;宾馆酒店", False),
            ("", False),
        ],
    )
    def test_is_attraction_like(self, raw_type: str, expected: bool) -> None:
        assert self._poi(raw_type).is_attraction_like is expected  # type: ignore[attr-defined]


class TestRouteRequest:
    def test_rejects_out_of_range_coordinates(self) -> None:
        from app.models.schemas import RouteRequest

        with pytest.raises(ValidationError):
            RouteRequest(
                origin_longitude=200,
                origin_latitude=30,
                destination_longitude=120,
                destination_latitude=30,
            )

    def test_rejects_unknown_route_type(self) -> None:
        from app.models.schemas import RouteRequest

        with pytest.raises(ValidationError):
            RouteRequest(
                origin_longitude=120,
                origin_latitude=30,
                destination_longitude=121,
                destination_latitude=31,
                route_type="flying",  # type: ignore[arg-type]
            )


class TestDayRouteRequest:
    def test_defaults_to_walking(self) -> None:
        """市内景点串联默认步行。"""
        from app.models.schemas import DayRouteRequest, Location

        req = DayRouteRequest(
            waypoints=[
                Location(longitude=120.1, latitude=30.2),
                Location(longitude=120.2, latitude=30.3),
            ]
        )
        assert req.route_type == "walking"

    def test_rejects_single_waypoint(self) -> None:
        from app.models.schemas import DayRouteRequest, Location

        with pytest.raises(ValidationError):
            DayRouteRequest(waypoints=[Location(longitude=120.1, latitude=30.2)])

    def test_rejects_too_many_waypoints(self) -> None:
        from app.models.schemas import DayRouteRequest, Location

        with pytest.raises(ValidationError):
            DayRouteRequest(
                waypoints=[
                    Location(longitude=120 + i * 0.01, latitude=30.0)
                    for i in range(13)
                ]
            )

    def test_rejects_unknown_route_type(self) -> None:
        from app.models.schemas import DayRouteRequest, Location

        with pytest.raises(ValidationError):
            DayRouteRequest(
                waypoints=[
                    Location(longitude=120.1, latitude=30.2),
                    Location(longitude=120.2, latitude=30.3),
                ],
                route_type="flying",  # type: ignore[arg-type]
            )


class TestTripPlan:
    def test_requires_at_least_one_day(self) -> None:
        from app.models.schemas import TripPlan

        with pytest.raises(ValidationError):
            TripPlan(city="杭州", start_date="2026-11-01", end_date="2026-11-01", days=[])
