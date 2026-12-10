"""工作流节点与图结构测试：高德事实回填、距离过滤、校验与失败分支。"""

from __future__ import annotations

from datetime import date

import pytest

from app.agents import nodes
from app.agents.graph import build_graph, get_compiled_graph, reset_graph_cache
from app.agents.nodes import (
    _LLMAttractionPick, _LLMBudget, _LLMDay, _LLMMeal, _LLMPlan,
    _first_type, _merge_plan, _normalize_meal_type, fail_node, route_after_validation, validate_plan_node,
)
from app.agents.state import build_initial_state
from app.core.errors import PlanGenerationError, UpstreamError
from app.models.schemas import Attraction, DayPlan, Location, Meal, POIInfo, TripPlan, WeatherInfo


def make_state(**overrides: object) -> dict:
    base = build_initial_state(
        city="杭州", start_date=date(2026, 11, 1), end_date=date(2026, 11, 2),
        transportation="公共交通", accommodation="经济型酒店", preferences=["自然风光"],
        free_text_input="", request_id="req-1",
    )
    base.update(overrides)  # type: ignore[typeddict-item]
    return base


def poi(name: str, poi_id: str, lng: float, lat: float, **kw: object) -> POIInfo:
    return POIInfo(
        id=poi_id, name=name, type=str(kw.get("type", "风景名胜;公园")),
        address=str(kw.get("address", "某地址")), location=Location(longitude=lng, latitude=lat),
        rating=kw.get("rating"), cost=kw.get("cost"),  # type: ignore[arg-type]
    )


def _make_empty_plan(*, days: int = 2, with_attractions: bool = False, meals: bool = True) -> TripPlan:
    return TripPlan(
        city="杭州", start_date="2026-11-01", end_date="2026-11-02",
        days=[
            DayPlan(
                date=f"2026-11-0{i + 1}", day_index=i, description="d",
                attractions=[Attraction(name="西湖", location=Location(longitude=120.1, latitude=30.2))] if with_attractions else [],
                meals=[Meal(type="breakfast", name="b"), Meal(type="lunch", name="l"), Meal(type="dinner", name="d")] if meals else [],
            )
            for i in range(days)
        ],
    )


class TestHelpers:
    @pytest.mark.parametrize(("raw", "expected"), [("风景名胜;公园广场;公园", "公园"), ("住宿服务;宾馆酒店", "宾馆酒店"), ("", ""), ("单一", "单一")])
    def test_first_type_takes_last_segment(self, raw: str, expected: str) -> None:
        assert _first_type(raw) == expected

    @pytest.mark.parametrize(("raw", "expected"), [("早餐", "breakfast"), ("午餐", "lunch"), ("晚餐", "dinner"), ("加餐", "snack"), ("BREAKFAST", "breakfast"), ("unknown", "lunch"), ("", "lunch")])
    def test_normalize_meal_type(self, raw: str, expected: str) -> None:
        assert _normalize_meal_type(raw) == expected


class TestPreferenceKeywords:
    def test_known_preference_expands_to_multiple_keywords(self) -> None:
        assert nodes._preference_keywords(["历史文化"]) == ["博物馆", "古迹"]

    def test_multiple_preferences_are_interleaved(self) -> None:
        assert nodes._preference_keywords(["美食", "艺术"]) == ["美食街", "美术馆", "小吃街", "艺术馆"]

    def test_duplicates_are_removed_but_order_kept(self) -> None:
        assert nodes._preference_keywords(["自然风光", "休闲"]) == ["公园", "古镇", "风景名胜", "茶馆"]

    def test_keyword_count_is_capped(self) -> None:
        result = nodes._preference_keywords(["历史文化", "自然风光", "美食", "购物", "艺术", "休闲"])
        assert len(result) == nodes.MAX_KEYWORDS and len(set(result)) == len(result)

    def test_unknown_preference_passes_through(self) -> None:
        assert nodes._preference_keywords(["夜游"]) == ["夜游"]

    def test_empty_preferences_fall_back_to_generic(self) -> None:
        assert nodes._preference_keywords([]) == ["景点"]

    def test_every_mapped_keyword_is_non_empty(self) -> None:
        assert all(kws and all(k.strip() for k in kws) for kws in nodes.PREFERENCE_KEYWORDS.values())


class TestDistanceFilter:
    def test_haversine_same_point_is_zero(self) -> None:
        assert nodes._haversine_km(120.0, 30.0, 120.0, 30.0) == pytest.approx(0.0)

    def test_haversine_known_distance(self) -> None:
        assert 0.1 < nodes._haversine_km(116.397128, 39.916527, 116.397026, 39.918058) < 0.3

    def test_haversine_chengdu_to_dujiangyan(self) -> None:
        assert 50 < nodes._haversine_km(104.065735, 30.659462, 103.646446, 31.002573) < 70

    @pytest.mark.asyncio
    async def test_far_attractions_are_dropped(self, monkeypatch: pytest.MonkeyPatch) -> None:
        near, far = poi("近处公园", "N1", 104.070, 30.660), poi("灌县古城", "F1", 103.646446, 31.002573)
        monkeypatch.setattr(nodes, "get_amap_client", lambda: type("C", (), {"search_attractions": staticmethod(lambda *a, **kw: _coro([near, far]))})())
        res = await nodes.fetch_attractions_node(make_state(preferences=["自然风光"], city_center={"longitude": 104.065735, "latitude": 30.659462}))  # type: ignore[arg-type]
        assert [p.name for p in res["attractions"]] == ["近处公园"]

    @pytest.mark.asyncio
    async def test_all_far_attractions_are_kept_with_warning(self, monkeypatch: pytest.MonkeyPatch) -> None:
        far = poi("灌县古城", "F1", 103.646446, 31.002573)
        monkeypatch.setattr(nodes, "get_amap_client", lambda: type("C", (), {"search_attractions": staticmethod(lambda *a, **kw: _coro([far]))})())
        res = await nodes.fetch_attractions_node(make_state(preferences=["自然风光"], city_center={"longitude": 104.065735, "latitude": 30.659462}))  # type: ignore[arg-type]
        assert [p.name for p in res["attractions"]] == ["灌县古城"] and any("超过" in w for w in res["warnings"])

    @pytest.mark.asyncio
    async def test_no_center_skips_filtering(self, monkeypatch: pytest.MonkeyPatch) -> None:
        far = poi("灌县古城", "F1", 103.646446, 31.002573)
        monkeypatch.setattr(nodes, "get_amap_client", lambda: type("C", (), {"search_attractions": staticmethod(lambda *a, **kw: _coro([far]))})())
        res = await nodes.fetch_attractions_node(make_state(preferences=["自然风光"], city_center=None))  # type: ignore[arg-type]
        assert [p.name for p in res["attractions"]] == ["灌县古城"]

    @pytest.mark.asyncio
    async def test_partial_keyword_failure_keeps_other_results(self, monkeypatch: pytest.MonkeyPatch) -> None:
        good = poi("西湖", "B1", 120.121358, 30.222692)
        async def _search(city: str, keywords: str, *, limit: int = 8):
            if keywords == "博物馆":
                raise UpstreamError("高德挂了")
            return [good]
        monkeypatch.setattr(nodes, "get_amap_client", lambda: type("C", (), {"search_attractions": staticmethod(_search)})())
        res = await nodes.fetch_attractions_node(make_state(preferences=["历史文化"], city_center=None))  # type: ignore[arg-type]
        assert [p.name for p in res["attractions"]] == ["西湖"] and any("博物馆" in w for w in res["warnings"])


async def _coro(val):
    return val


class TestMergePlan:
    def test_backfills_real_coordinates_from_amap(self) -> None:
        state = make_state(attractions=[poi("西湖", "B1", 120.121358, 30.222692, rating=4.7)], hotels=[], weather=[])
        llm_plan = _LLMPlan(
            days=[
                _LLMDay(day_index=0, description="西湖一日游", attractions=[_LLMAttractionPick(name="西湖", visit_duration=150)],
                        meals=[_LLMMeal(type="早餐", name="知味观", estimated_cost=25), _LLMMeal(type="午餐", name="楼外楼", estimated_cost=80), _LLMMeal(type="晚餐", name="外婆家", estimated_cost=60)]),
                _LLMDay(day_index=1, description="第二天", attractions=[_LLMAttractionPick(name="西湖")]),
            ],
            overall_suggestions="早点出门",
        )
        plan = _merge_plan(state, llm_plan)  # type: ignore[arg-type]
        attr = plan.days[0].attractions[0]
        assert plan.city == "杭州" and len(plan.days) == 2 and attr.name == "西湖" and attr.poi_id == "B1"
        assert attr.location.longitude == pytest.approx(120.121358) and attr.location.latitude == pytest.approx(30.222692) and attr.rating == pytest.approx(4.7)

    def test_deduplicates_repeated_attractions(self) -> None:
        state = make_state(attractions=[poi("西湖", "B1", 120.1, 30.2)], hotels=[], weather=[])
        llm_plan = _LLMPlan(days=[_LLMDay(day_index=0, description="d1", attractions=[_LLMAttractionPick(name="西湖")]), _LLMDay(day_index=1, description="d2", attractions=[_LLMAttractionPick(name="西湖")])])
        plan = _merge_plan(state, llm_plan)  # type: ignore[arg-type]
        assert sum(len(d.attractions) for d in plan.days) == 1

    def test_drops_hallucinated_attraction_names(self) -> None:
        state = make_state(attractions=[poi("西湖", "B1", 120.1, 30.2)], hotels=[], weather=[])
        llm_plan = _LLMPlan(days=[_LLMDay(day_index=0, description="d1", attractions=[_LLMAttractionPick(name="完全不存在的虚构景点"), _LLMAttractionPick(name="西湖")]), _LLMDay(day_index=1, description="d2", attractions=[])])
        plan = _merge_plan(state, llm_plan)  # type: ignore[arg-type]
        assert [a.name for d in plan.days for a in d.attractions] == ["西湖"]

    def test_tolerates_partial_name_match(self) -> None:
        state = make_state(attractions=[poi("杭州西湖风景名胜区", "B1", 120.1, 30.2)], hotels=[], weather=[])
        llm_plan = _LLMPlan(days=[_LLMDay(day_index=0, description="d1", attractions=[_LLMAttractionPick(name="西湖")]), _LLMDay(day_index=1, description="d2", attractions=[])])
        assert _merge_plan(state, llm_plan).days[0].attractions[0].name == "杭州西湖风景名胜区"  # type: ignore[arg-type]

    def test_pads_missing_days_instead_of_silently_dropping(self) -> None:
        state = make_state(attractions=[poi("西湖", "B1", 120.1, 30.2)], hotels=[], weather=[])
        plan = _merge_plan(state, _LLMPlan(days=[_LLMDay(day_index=0, description="只有一天", attractions=[])]))  # type: ignore[arg-type]
        assert len(plan.days) == 2 and plan.days[1].date == "2026-11-02" and "自由活动" in plan.days[1].description

    def test_attaches_weather_by_date(self) -> None:
        state = make_state(attractions=[poi("西湖", "B1", 120.1, 30.2)], hotels=[], weather=[
            WeatherInfo(date="2026-11-01", day_weather="多云", day_temp=20), WeatherInfo(date="2026-11-02", day_weather="晴", day_temp=22),
        ])
        plan = _merge_plan(state, _LLMPlan(days=[_LLMDay(day_index=0, description="d1", attractions=[]), _LLMDay(day_index=1, description="d2", attractions=[])]))  # type: ignore[arg-type]
        assert len(plan.weather_info) == 2 and plan.weather_info[0].date == "2026-11-01"

    def test_budget_total_is_summed(self) -> None:
        state = make_state(attractions=[poi("西湖", "B1", 120.1, 30.2)], hotels=[], weather=[])
        llm_plan = _LLMPlan(days=[_LLMDay(day_index=0, description="d1", attractions=[]), _LLMDay(day_index=1, description="d2", attractions=[])],
                            budget=_LLMBudget(total_attractions=100, total_hotels=600, total_meals=300, total_transportation=50))
        plan = _merge_plan(state, llm_plan)  # type: ignore[arg-type]
        assert plan.budget is not None and plan.budget.total == 1050

    def test_negative_budget_is_clamped(self) -> None:
        state = make_state(attractions=[poi("西湖", "B1", 120.1, 30.2)], hotels=[], weather=[])
        llm_plan = _LLMPlan(days=[_LLMDay(day_index=0, description="d1", attractions=[]), _LLMDay(day_index=1, description="d2", attractions=[])],
                            budget=_LLMBudget(total_attractions=-500))
        plan = _merge_plan(state, llm_plan)  # type: ignore[arg-type]
        assert plan.budget is not None and plan.budget.total_attractions == 0 and plan.budget.total >= 0


class TestValidation:
    async def test_flags_zero_attractions_as_error(self) -> None:
        res = await validate_plan_node(make_state(plan=_make_empty_plan()))  # type: ignore[arg-type]
        assert any("没有任何景点" in e for e in res["validation_errors"])

    async def test_flags_wrong_day_count_as_error(self) -> None:
        res = await validate_plan_node(make_state(plan=_make_empty_plan(days=1)))  # type: ignore[arg-type]
        assert any("行程天数不符" in e for e in res["validation_errors"])

    async def test_warns_on_missing_meals(self) -> None:
        res = await validate_plan_node(make_state(plan=_make_empty_plan(with_attractions=True, meals=False)))  # type: ignore[arg-type]
        assert any("缺少餐食" in w for w in res["warnings"])

    async def test_warns_on_missing_weather(self) -> None:
        res = await validate_plan_node(make_state(plan=_make_empty_plan(with_attractions=True)))  # type: ignore[arg-type]
        assert any("天气" in w for w in res["warnings"])

    async def test_does_not_duplicate_weather_warning(self) -> None:
        res = await validate_plan_node(make_state(plan=_make_empty_plan(with_attractions=True), warnings=["行程日期超出高德天气预报范围，行程未参考天气因素"]))  # type: ignore[arg-type]
        assert [w for w in res["warnings"] if "天气" in w] == []


class TestRouting:
    def test_routes_to_fail_on_errors(self) -> None:
        assert route_after_validation({"validation_errors": ["boom"]}) == "fail"

    def test_routes_to_end_when_clean(self) -> None:
        assert route_after_validation({"validation_errors": []}) == "end"


class TestFailNode:
    async def test_raises_instead_of_returning_fake_data(self) -> None:
        with pytest.raises(PlanGenerationError) as exc:
            await fail_node({"validation_errors": ["没有景点"], "warnings": [], "request_id": "r1"})
        assert "没有景点" in str(exc.value) and exc.value.detail["request_id"] == "r1"


class TestGraphStructure:
    def test_graph_compiles_with_expected_nodes(self) -> None:
        reset_graph_cache()
        assert {"resolve_city", "fetch_attractions", "fetch_hotels", "fetch_weather", "generate_plan", "validate", "fail"} <= set(get_compiled_graph().get_graph().nodes)

    def test_parallel_fan_out_from_resolve_city(self) -> None:
        edges = build_graph().compile().get_graph().edges
        assert {e.target for e in edges if e.source == "resolve_city"} == {"fetch_attractions", "fetch_hotels", "fetch_weather"}

    def test_three_sources_converge_on_generate_plan(self) -> None:
        edges = build_graph().compile().get_graph().edges
        assert {e.source for e in edges if e.target == "generate_plan"} == {"fetch_attractions", "fetch_hotels", "fetch_weather"}


class TestGeneratePlanNode:
    async def test_raises_when_no_attractions(self) -> None:
        with pytest.raises(PlanGenerationError) as exc:
            await nodes.generate_plan_node(make_state(attractions=[]))  # type: ignore[arg-type]
        assert "没有可用的景点数据" in str(exc.value)

    async def test_guards_against_none_llm_result(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(nodes, "get_structured_model", lambda *_a, **_kw: type("M", (), {"ainvoke": staticmethod(lambda _m: _coro(None))})())
        with pytest.raises(PlanGenerationError) as exc:
            await nodes.generate_plan_node(make_state(attractions=[poi("西湖", "B1", 120.1, 30.2)]))  # type: ignore[arg-type]
        assert "NoneType" not in exc.value.message and "days" not in exc.value.message
