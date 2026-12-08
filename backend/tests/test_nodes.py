"""工作流节点与图结构测试。

用假的高德客户端与假的 LLM，验证：
- 事实字段（坐标/地址/评分）从高德回填，而不是 LLM 编造；
- LLM 少返回天数时补齐而不是静默丢天；
- 校验失败时显式抛错，不返回假数据。
"""

from __future__ import annotations

from datetime import date

import pytest

from app.agents import nodes
from app.agents.nodes import (
    _first_type,
    _merge_plan,
    _normalize_meal_type,
    fail_node,
    route_after_validation,
    validate_plan_node,
)
from app.agents.nodes import _LLMAttractionPick, _LLMDay, _LLMMeal, _LLMPlan
from app.agents.state import build_initial_state
from app.core.errors import PlanGenerationError, UpstreamError
from app.models.schemas import Location, POIInfo, WeatherInfo


def make_state(**overrides: object) -> dict:
    base = build_initial_state(
        city="杭州",
        start_date=date(2026, 11, 1),
        end_date=date(2026, 11, 2),
        transportation="公共交通",
        accommodation="经济型酒店",
        preferences=["自然风光"],
        free_text_input="",
        request_id="req-1",
    )
    base.update(overrides)  # type: ignore[typeddict-item]
    return base


def poi(name: str, poi_id: str, lng: float, lat: float, **kw: object) -> POIInfo:
    return POIInfo(
        id=poi_id,
        name=name,
        type=str(kw.get("type", "风景名胜;公园")),
        address=str(kw.get("address", "某地址")),
        location=Location(longitude=lng, latitude=lat),
        rating=kw.get("rating"),  # type: ignore[arg-type]
        cost=kw.get("cost"),  # type: ignore[arg-type]
    )


class TestHelpers:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("风景名胜;公园广场;公园", "公园"),
            ("住宿服务;宾馆酒店", "宾馆酒店"),
            ("", ""),
            ("单一", "单一"),
        ],
    )
    def test_first_type_takes_last_segment(self, raw: str, expected: str) -> None:
        assert _first_type(raw) == expected

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("早餐", "breakfast"),
            ("午餐", "lunch"),
            ("晚餐", "dinner"),
            ("加餐", "snack"),
            ("BREAKFAST", "breakfast"),
            ("unknown", "lunch"),
            ("", "lunch"),
        ],
    )
    def test_normalize_meal_type(self, raw: str, expected: str) -> None:
        assert _normalize_meal_type(raw) == expected


class TestPreferenceKeywords:
    """偏好 → 检索词翻译。

    回归背景：旧实现直接把用户偏好当关键词丢给高德，``keywords=美食``
    返回的是火锅店/米线店，``keywords=博物馆`` 返回的是公园，行程里因此
    出现「XX 火锅店」被当作景点。
    """

    def test_known_preference_expands_to_multiple_keywords(self) -> None:
        assert nodes._preference_keywords(["历史文化"]) == ["博物馆", "古迹"]

    def test_multiple_preferences_are_interleaved(self) -> None:
        # 轮流取：各偏好先取第一个关键词，再取第二个。
        # 这样 4 个关键词名额能覆盖全部偏好，而不是被第一个偏好占满。
        result = nodes._preference_keywords(["美食", "艺术"])
        assert result == ["美食街", "美术馆", "小吃街", "艺术馆"]

    def test_duplicates_are_removed_but_order_kept(self) -> None:
        result = nodes._preference_keywords(["自然风光", "休闲"])
        assert result == ["公园", "古镇", "风景名胜", "茶馆"]

    def test_keyword_count_is_capped(self) -> None:
        # 每个关键词一次高德请求，超过 MAX_KEYWORDS 会顶爆个人 key 的 QPS
        result = nodes._preference_keywords(
            ["历史文化", "自然风光", "美食", "购物", "艺术", "休闲"]
        )
        assert len(result) == nodes.MAX_KEYWORDS
        assert len(set(result)) == len(result)

    def test_unknown_preference_passes_through(self) -> None:
        assert nodes._preference_keywords(["夜游"]) == ["夜游"]

    def test_empty_preferences_fall_back_to_generic(self) -> None:
        assert nodes._preference_keywords([]) == ["景点"]

    def test_every_mapped_keyword_is_non_empty(self) -> None:
        for keywords in nodes.PREFERENCE_KEYWORDS.values():
            assert keywords
            assert all(k.strip() for k in keywords)


class TestDistanceFilter:
    def test_haversine_same_point_is_zero(self) -> None:
        assert nodes._haversine_km(120.0, 30.0, 120.0, 30.0) == pytest.approx(0.0)

    def test_haversine_known_distance(self) -> None:
        # 北京天安门 → 故宫，直线约 1 公里量级
        distance = nodes._haversine_km(116.397128, 39.916527, 116.397026, 39.918058)
        assert 0.1 < distance < 0.3

    def test_haversine_chengdu_to_dujiangyan(self) -> None:
        # 成都市中心 → 都江堰灌县古城，实测约 55-60 公里
        distance = nodes._haversine_km(104.065735, 30.659462, 103.646446, 31.002573)
        assert 50 < distance < 70

    @pytest.mark.asyncio
    async def test_far_attractions_are_dropped(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """距市中心超 40 公里的 POI 不该进入候选。"""
        near = poi("近处公园", "N1", 104.070, 30.660)
        far = poi("灌县古城", "F1", 103.646446, 31.002573)

        class FakeClient:
            async def search_attractions(self, city: str, keywords: str, *, limit: int = 8):
                return [near, far]

        monkeypatch.setattr(nodes, "get_amap_client", lambda: FakeClient())

        state = make_state(
            preferences=["自然风光"],
            city_center={"longitude": 104.065735, "latitude": 30.659462},
        )
        result = await nodes.fetch_attractions_node(state)  # type: ignore[arg-type]

        names = [p.name for p in result["attractions"]]
        assert names == ["近处公园"]

    @pytest.mark.asyncio
    async def test_all_far_attractions_are_kept_with_warning(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """全都超距时保留结果，但必须告知用户。"""
        far = poi("灌县古城", "F1", 103.646446, 31.002573)

        class FakeClient:
            async def search_attractions(self, city: str, keywords: str, *, limit: int = 8):
                return [far]

        monkeypatch.setattr(nodes, "get_amap_client", lambda: FakeClient())

        state = make_state(
            preferences=["自然风光"],
            city_center={"longitude": 104.065735, "latitude": 30.659462},
        )
        result = await nodes.fetch_attractions_node(state)  # type: ignore[arg-type]

        assert [p.name for p in result["attractions"]] == ["灌县古城"]
        assert any("超过" in w for w in result["warnings"])

    @pytest.mark.asyncio
    async def test_no_center_skips_filtering(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """拿不到市中心坐标时不应误删数据。"""
        far = poi("灌县古城", "F1", 103.646446, 31.002573)

        class FakeClient:
            async def search_attractions(self, city: str, keywords: str, *, limit: int = 8):
                return [far]

        monkeypatch.setattr(nodes, "get_amap_client", lambda: FakeClient())

        state = make_state(preferences=["自然风光"], city_center=None)
        result = await nodes.fetch_attractions_node(state)  # type: ignore[arg-type]

        assert [p.name for p in result["attractions"]] == ["灌县古城"]

    @pytest.mark.asyncio
    async def test_partial_keyword_failure_keeps_other_results(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """单个关键词失败只降级，不应整体失败。"""
        good = poi("西湖", "B1", 120.121358, 30.222692)

        class FakeClient:
            async def search_attractions(self, city: str, keywords: str, *, limit: int = 8):
                if keywords == "博物馆":
                    raise UpstreamError("高德挂了")
                return [good]

        monkeypatch.setattr(nodes, "get_amap_client", lambda: FakeClient())

        state = make_state(preferences=["历史文化"], city_center=None)
        result = await nodes.fetch_attractions_node(state)  # type: ignore[arg-type]

        assert [p.name for p in result["attractions"]] == ["西湖"]
        assert any("博物馆" in w for w in result["warnings"])


class TestMergePlan:
    def test_backfills_real_coordinates_from_amap(self) -> None:
        """核心回归：坐标必须来自高德，不是 LLM 编的。"""
        state = make_state(
            attractions=[poi("西湖", "B1", 120.121358, 30.222692, rating=4.7)],
            hotels=[],
            weather=[],
        )
        llm_plan = _LLMPlan(
            days=[
                _LLMDay(
                    day_index=0,
                    description="西湖一日游",
                    attractions=[
                        _LLMAttractionPick(name="西湖", visit_duration=150)
                    ],
                    meals=[
                        _LLMMeal(type="早餐", name="知味观", estimated_cost=25),
                        _LLMMeal(type="午餐", name="楼外楼", estimated_cost=80),
                        _LLMMeal(type="晚餐", name="外婆家", estimated_cost=60),
                    ],
                ),
                _LLMDay(
                    day_index=1,
                    description="第二天",
                    attractions=[_LLMAttractionPick(name="西湖")],
                ),
            ],
            overall_suggestions="早点出门",
        )
        plan = _merge_plan(state, llm_plan)  # type: ignore[arg-type]

        assert plan.city == "杭州"
        assert len(plan.days) == 2
        attr = plan.days[0].attractions[0]
        assert attr.name == "西湖"
        assert attr.location.longitude == pytest.approx(120.121358)
        assert attr.location.latitude == pytest.approx(30.222692)
        assert attr.rating == pytest.approx(4.7)
        assert attr.poi_id == "B1"

    def test_deduplicates_repeated_attractions(self) -> None:
        state = make_state(
            attractions=[poi("西湖", "B1", 120.1, 30.2)], hotels=[], weather=[]
        )
        llm_plan = _LLMPlan(
            days=[
                _LLMDay(
                    day_index=0,
                    description="d1",
                    attractions=[_LLMAttractionPick(name="西湖")],
                ),
                _LLMDay(
                    day_index=1,
                    description="d2",
                    attractions=[_LLMAttractionPick(name="西湖")],
                ),
            ]
        )
        plan = _merge_plan(state, llm_plan)  # type: ignore[arg-type]
        total = sum(len(d.attractions) for d in plan.days)
        assert total == 1, "同一个景点不应在两天重复出现"

    def test_drops_hallucinated_attraction_names(self) -> None:
        """LLM 编造的景点名不在候选里时必须丢弃，不能变成假数据。"""
        state = make_state(
            attractions=[poi("西湖", "B1", 120.1, 30.2)], hotels=[], weather=[]
        )
        llm_plan = _LLMPlan(
            days=[
                _LLMDay(
                    day_index=0,
                    description="d1",
                    attractions=[
                        _LLMAttractionPick(name="完全不存在的虚构景点"),
                        _LLMAttractionPick(name="西湖"),
                    ],
                ),
                _LLMDay(day_index=1, description="d2", attractions=[]),
            ]
        )
        plan = _merge_plan(state, llm_plan)  # type: ignore[arg-type]
        names = [a.name for d in plan.days for a in d.attractions]
        assert names == ["西湖"]

    def test_tolerates_partial_name_match(self) -> None:
        state = make_state(
            attractions=[poi("杭州西湖风景名胜区", "B1", 120.1, 30.2)],
            hotels=[],
            weather=[],
        )
        llm_plan = _LLMPlan(
            days=[
                _LLMDay(
                    day_index=0,
                    description="d1",
                    attractions=[_LLMAttractionPick(name="西湖")],
                ),
                _LLMDay(day_index=1, description="d2", attractions=[]),
            ]
        )
        plan = _merge_plan(state, llm_plan)  # type: ignore[arg-type]
        assert plan.days[0].attractions[0].name == "杭州西湖风景名胜区"

    def test_pads_missing_days_instead_of_silently_dropping(self) -> None:
        state = make_state(
            attractions=[poi("西湖", "B1", 120.1, 30.2)], hotels=[], weather=[]
        )
        llm_plan = _LLMPlan(
            days=[_LLMDay(day_index=0, description="只有一天", attractions=[])]
        )
        plan = _merge_plan(state, llm_plan)  # type: ignore[arg-type]
        assert len(plan.days) == 2
        assert plan.days[1].date == "2026-11-02"
        assert "自由活动" in plan.days[1].description

    def test_attaches_weather_by_date(self) -> None:
        state = make_state(
            attractions=[poi("西湖", "B1", 120.1, 30.2)],
            hotels=[],
            weather=[
                WeatherInfo(date="2026-11-01", day_weather="多云", day_temp=20),
                WeatherInfo(date="2026-11-02", day_weather="晴", day_temp=22),
            ],
        )
        llm_plan = _LLMPlan(
            days=[
                _LLMDay(day_index=0, description="d1", attractions=[]),
                _LLMDay(day_index=1, description="d2", attractions=[]),
            ]
        )
        plan = _merge_plan(state, llm_plan)  # type: ignore[arg-type]
        assert len(plan.weather_info) == 2
        assert plan.weather_info[0].date == "2026-11-01"

    def test_budget_total_is_summed(self) -> None:
        from app.agents.nodes import _LLMBudget

        state = make_state(
            attractions=[poi("西湖", "B1", 120.1, 30.2)], hotels=[], weather=[]
        )
        llm_plan = _LLMPlan(
            days=[
                _LLMDay(day_index=0, description="d1", attractions=[]),
                _LLMDay(day_index=1, description="d2", attractions=[]),
            ],
            budget=_LLMBudget(
                total_attractions=100,
                total_hotels=600,
                total_meals=300,
                total_transportation=50,
            ),
        )
        plan = _merge_plan(state, llm_plan)  # type: ignore[arg-type]
        assert plan.budget is not None
        assert plan.budget.total == 1050

    def test_negative_budget_is_clamped(self) -> None:
        from app.agents.nodes import _LLMBudget

        state = make_state(
            attractions=[poi("西湖", "B1", 120.1, 30.2)], hotels=[], weather=[]
        )
        llm_plan = _LLMPlan(
            days=[
                _LLMDay(day_index=0, description="d1", attractions=[]),
                _LLMDay(day_index=1, description="d2", attractions=[]),
            ],
            budget=_LLMBudget(total_attractions=-500),
        )
        plan = _merge_plan(state, llm_plan)  # type: ignore[arg-type]
        assert plan.budget is not None
        assert plan.budget.total_attractions == 0
        assert plan.budget.total >= 0


class TestValidation:
    async def test_flags_zero_attractions_as_error(self) -> None:
        state = make_state(
            plan=_make_empty_plan(),
        )
        result = await validate_plan_node(state)  # type: ignore[arg-type]
        assert any("没有任何景点" in e for e in result["validation_errors"])

    async def test_flags_wrong_day_count_as_error(self) -> None:
        state = make_state(plan=_make_empty_plan(days=1))
        result = await validate_plan_node(state)  # type: ignore[arg-type]
        assert any("行程天数不符" in e for e in result["validation_errors"])

    async def test_warns_on_missing_meals(self) -> None:
        state = make_state(plan=_make_empty_plan(with_attractions=True, meals=False))
        result = await validate_plan_node(state)  # type: ignore[arg-type]
        assert any("缺少餐食" in w for w in result["warnings"])

    async def test_warns_on_missing_weather(self) -> None:
        state = make_state(plan=_make_empty_plan(with_attractions=True))
        result = await validate_plan_node(state)  # type: ignore[arg-type]
        assert any("天气" in w for w in result["warnings"])

    async def test_does_not_duplicate_weather_warning(self) -> None:
        """上游已说明天气缺失原因时，不应再重复追加。"""
        state = make_state(
            plan=_make_empty_plan(with_attractions=True),
            warnings=["行程日期超出高德天气预报范围，行程未参考天气因素"],
        )
        result = await validate_plan_node(state)  # type: ignore[arg-type]
        weather_warnings = [w for w in result["warnings"] if "天气" in w]
        assert weather_warnings == []


class TestRouting:
    def test_routes_to_fail_on_errors(self) -> None:
        assert route_after_validation({"validation_errors": ["boom"]}) == "fail"

    def test_routes_to_end_when_clean(self) -> None:
        assert route_after_validation({"validation_errors": []}) == "end"


class TestFailNode:
    async def test_raises_instead_of_returning_fake_data(self) -> None:
        """核心回归：旧实现在这里返回 "XX景点1" + 北京坐标的假计划。"""
        with pytest.raises(PlanGenerationError) as exc:
            await fail_node(
                {"validation_errors": ["没有景点"], "warnings": [], "request_id": "r1"}
            )
        assert "没有景点" in str(exc.value)
        assert exc.value.detail["request_id"] == "r1"


class TestGraphStructure:
    def test_graph_compiles_with_expected_nodes(self) -> None:
        from app.agents.graph import get_compiled_graph, reset_graph_cache

        reset_graph_cache()
        graph = get_compiled_graph()
        node_names = set(graph.get_graph().nodes)
        assert {
            "resolve_city",
            "fetch_attractions",
            "fetch_hotels",
            "fetch_weather",
            "generate_plan",
            "validate",
            "fail",
        } <= node_names

    def test_parallel_fan_out_from_resolve_city(self) -> None:
        from app.agents.graph import build_graph

        graph = build_graph().compile()
        edges = graph.get_graph().edges
        targets = {e.target for e in edges if e.source == "resolve_city"}
        assert targets == {"fetch_attractions", "fetch_hotels", "fetch_weather"}

    def test_three_sources_converge_on_generate_plan(self) -> None:
        from app.agents.graph import build_graph

        graph = build_graph().compile()
        edges = graph.get_graph().edges
        sources = {e.source for e in edges if e.target == "generate_plan"}
        assert sources == {"fetch_attractions", "fetch_hotels", "fetch_weather"}


class TestGeneratePlanNode:
    async def test_raises_when_no_attractions(self) -> None:
        state = make_state(attractions=[])
        with pytest.raises(PlanGenerationError) as exc:
            await nodes.generate_plan_node(state)  # type: ignore[arg-type]
        assert "没有可用的景点数据" in str(exc.value)

    async def test_guards_against_none_llm_result(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """回归（SpecFuzz Bug #1）：LLM 结构化输出返回 None 时不抛 AttributeError。"""

        class NullModel:
            async def ainvoke(self, messages: object) -> None:
                return None

        monkeypatch.setattr(nodes, "get_structured_model", lambda *_a, **_kw: NullModel())
        state = make_state(attractions=[poi("西湖", "B1", 120.1, 30.2)])
        with pytest.raises(PlanGenerationError) as exc:
            await nodes.generate_plan_node(state)  # type: ignore[arg-type]
        assert "NoneType" not in exc.value.message
        assert "days" not in exc.value.message


# ----------------------------------------------------------------------
# 辅助构造
# ----------------------------------------------------------------------
def _make_empty_plan(*, days: int = 2, with_attractions: bool = False, meals: bool = True):
    from app.models.schemas import Attraction, DayPlan, Meal, TripPlan

    result_days = []
    for i in range(days):
        result_days.append(
            DayPlan(
                date=f"2026-11-0{i + 1}",
                day_index=i,
                description="d",
                attractions=(
                    [
                        Attraction(
                            name="西湖",
                            location=Location(longitude=120.1, latitude=30.2),
                        )
                    ]
                    if with_attractions
                    else []
                ),
                meals=(
                    [
                        Meal(type="breakfast", name="b"),
                        Meal(type="lunch", name="l"),
                        Meal(type="dinner", name="d"),
                    ]
                    if meals
                    else []
                ),
            )
        )
    return TripPlan(
        city="杭州",
        start_date="2026-11-01",
        end_date="2026-11-02",
        days=result_days,
    )
