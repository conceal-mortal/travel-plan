"""行程规划服务层测试：SSE 事件流与错误传播。

用假的图（stub）替换 LangGraph 工作流，专注验证服务层的编排逻辑：
进度单调递增、事件结构正确、失败时抛错而不是返回假数据。
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import date
from typing import Any

import pytest

from app.core.errors import PlanGenerationError
from app.models.schemas import TripRequest
from app.services.trip_planner_service import (
    ProgressEvent,
    TripPlannerService,
    _PARALLEL_BASE,
    _PARALLEL_SPAN,
    _PARALLEL_STAGES,
    _STAGE_META,
)


class FakeGraph:
    """模拟 LangGraph 编译产物的 ``astream`` / ``ainvoke``。

    真实图里 ``generate_plan`` 节点会返回 ``{"plan": ...}``，服务层再从
    汇总后的状态里取 plan。这里若给了 ``plan`` 就自动注入到 generate_plan
    的增量中，保证与服务层契约一致。
    """

    def __init__(self, chunks: list[dict[str, Any]], *, plan: Any = None) -> None:
        self._chunks = [dict(c) for c in chunks]
        if plan is not None:
            for chunk in self._chunks:
                if "generate_plan" in chunk and isinstance(chunk["generate_plan"], dict):
                    chunk["generate_plan"].setdefault("plan", plan)
                    break
            else:
                self._chunks.append({"generate_plan": {"plan": plan}})
        self._plan = plan

    async def astream(
        self, initial: dict[str, Any], stream_mode: str = "updates"
    ) -> AsyncIterator[dict[str, Any]]:
        for chunk in self._chunks:
            yield chunk

    async def ainvoke(self, initial: dict[str, Any]) -> dict[str, Any]:
        state = dict(initial)
        for chunk in self._chunks:
            for _node, update in chunk.items():
                if isinstance(update, dict):
                    state.update(update)
        return state


def make_request() -> TripRequest:
    return TripRequest(
        city="杭州",
        start_date=date(2026, 11, 1),
        end_date=date(2026, 11, 2),
        preferences=["自然风光"],
    )


def make_service(graph: FakeGraph) -> TripPlannerService:
    service = TripPlannerService.__new__(TripPlannerService)
    service._graph = graph  # type: ignore[attr-defined]
    return service


class TestProgressEvent:
    def test_to_dict(self) -> None:
        event = ProgressEvent(stage="x", message="y", progress=50, data={"k": 1})
        assert event.to_dict() == {
            "stage": "x",
            "message": "y",
            "progress": 50,
            "data": {"k": 1},
        }

    def test_default_data_is_not_shared(self) -> None:
        a = ProgressEvent(stage="a", message="", progress=1)
        b = ProgressEvent(stage="b", message="", progress=2)
        a.data["x"] = 1
        assert b.data == {}


class TestStreamPlanProgress:
    async def test_progress_is_monotonic_even_when_parallel_out_of_order(
        self,
    ) -> None:
        """核心回归：三个并行检索节点乱序完成时进度不能倒退。"""
        graph = FakeGraph(
            [
                {"resolve_city": {"adcode": "330100"}},
                # 故意乱序：先 hotels，再 weather，最后 attractions
                {"fetch_hotels": {"hotels": []}},
                {"fetch_weather": {"weather": []}},
                {"fetch_attractions": {"attractions": []}},
                {"generate_plan": {}},
                {"validate": {"validation_errors": []}},
            ],
            plan=_plan_stub(),
        )
        service = make_service(graph)
        events = [e async for e in service.stream_plan(make_request())]

        progresses = [e.progress for e in events if isinstance(e, ProgressEvent)]
        assert progresses == sorted(progresses), f"进度倒退：{progresses}"
        assert progresses[-1] == 100

    async def test_parallel_stages_share_progress_budget(self) -> None:
        """三个并行阶段应共同推进 25% -> 70%，而不是各占固定值。"""
        graph = FakeGraph(
            [
                {"resolve_city": {}},
                {"fetch_attractions": {}},
                {"fetch_hotels": {}},
                {"fetch_weather": {}},
                {"generate_plan": {}},
                {"validate": {"validation_errors": []}},
            ],
            plan=_plan_stub(),
        )
        service = make_service(graph)
        events = [e async for e in service.stream_plan(make_request())]
        by_stage = {
            e.stage: e.progress for e in events if isinstance(e, ProgressEvent)
        }

        assert by_stage["resolve_city"] == 10
        assert by_stage["fetch_attractions"] == _PARALLEL_BASE + _PARALLEL_SPAN // 3
        assert by_stage["fetch_hotels"] == _PARALLEL_BASE + _PARALLEL_SPAN * 2 // 3
        assert by_stage["fetch_weather"] == _PARALLEL_BASE + _PARALLEL_SPAN
        assert by_stage["generate_plan"] == 80
        assert by_stage["validate"] == 95
        assert by_stage["done"] == 100

    async def test_parallel_stage_progress_independent_of_completion_order(
        self,
    ) -> None:
        orders = [
            ["fetch_attractions", "fetch_hotels", "fetch_weather"],
            ["fetch_weather", "fetch_attractions", "fetch_hotels"],
            ["fetch_hotels", "fetch_weather", "fetch_attractions"],
        ]
        for order in orders:
            graph = FakeGraph(
                [{"resolve_city": {}}]
                + [{name: {}} for name in order]
                + [{"generate_plan": {}}, {"validate": {"validation_errors": []}}],
                plan=_plan_stub(),
            )
            service = make_service(graph)
            events = [e async for e in service.stream_plan(make_request())]
            progresses = [e.progress for e in events if isinstance(e, ProgressEvent)]
            assert progresses == sorted(progresses), f"顺序 {order} 导致倒退：{progresses}"

    async def test_emits_start_event_first(self) -> None:
        graph = FakeGraph(
            [{"resolve_city": {}}, {"generate_plan": {}}, {"validate": {"validation_errors": []}}],
            plan=_plan_stub(),
        )
        service = make_service(graph)
        events = [e async for e in service.stream_plan(make_request())]
        first = events[0]
        assert isinstance(first, ProgressEvent)
        assert first.stage == "start"
        assert first.progress == 2

    async def test_yields_plan_last(self) -> None:
        graph = FakeGraph(
            [{"resolve_city": {}}, {"generate_plan": {}}, {"validate": {"validation_errors": []}}],
            plan=_plan_stub(),
        )
        service = make_service(graph)
        events = [e async for e in service.stream_plan(make_request())]
        assert not isinstance(events[-1], ProgressEvent), "最后一个元素必须是 TripPlan"

    async def test_stage_meta_has_no_parallel_entries(self) -> None:
        """并行阶段不能出现在固定进度表里，否则会与共享进度冲突。"""
        assert not (set(_PARALLEL_STAGES) & set(_STAGE_META))

    async def test_completed_list_grows(self) -> None:
        graph = FakeGraph(
            [
                {"resolve_city": {}},
                {"fetch_attractions": {}},
                {"fetch_hotels": {}},
                {"fetch_weather": {}},
                {"generate_plan": {}},
                {"validate": {"validation_errors": []}},
            ],
            plan=_plan_stub(),
        )
        service = make_service(graph)
        events = [e async for e in service.stream_plan(make_request())]
        sizes = [
            len(e.data.get("completed", []))
            for e in events
            if isinstance(e, ProgressEvent) and "completed" in e.data
        ]
        assert sizes == sorted(sizes)
        # completed 记录全部已完成阶段（含串行阶段），至少应覆盖三个并行检索
        validate_event = next(
            e
            for e in events
            if isinstance(e, ProgressEvent) and e.stage == "validate"
        )
        assert set(_PARALLEL_STAGES) <= set(validate_event.data["completed"])


class TestStreamPlanErrors:
    async def test_propagates_plan_generation_error(self) -> None:
        class FailingGraph(FakeGraph):
            async def astream(self, initial, stream_mode="updates"):  # type: ignore[no-untyped-def]
                yield {"resolve_city": {}}
                raise PlanGenerationError("没有景点", detail={"x": 1})

        service = make_service(FailingGraph([]))
        events: list[Any] = []
        with pytest.raises(PlanGenerationError):
            async for event in service.stream_plan(make_request()):
                events.append(event)

        assert any(
            isinstance(e, ProgressEvent) and e.stage == "error" for e in events
        )

    async def test_wraps_unexpected_exception(self) -> None:
        class BoomGraph(FakeGraph):
            async def astream(self, initial, stream_mode="updates"):  # type: ignore[no-untyped-def]
                yield {"resolve_city": {}}
                raise RuntimeError("boom")

        service = make_service(BoomGraph([]))
        with pytest.raises(PlanGenerationError) as exc:
            async for _ in service.stream_plan(make_request()):
                pass
        # 回归（SpecFuzz Bug #1）：不向客户端泄露原始 Python 异常字符串
        assert "boom" not in exc.value.message
        assert exc.value.internal_detail == {"error": "boom"}

    async def test_raises_when_no_plan_produced(self) -> None:
        graph = FakeGraph(
            [{"resolve_city": {}}, {"validate": {"validation_errors": []}}], plan=None
        )
        service = make_service(graph)
        with pytest.raises(PlanGenerationError):
            async for _ in service.stream_plan(make_request()):
                pass


class TestPlanTrip:
    async def test_returns_plan_and_meta(self) -> None:
        plan = _plan_stub()
        graph = FakeGraph(
            [
                {"resolve_city": {}},
                {"fetch_attractions": {"warnings": ["w1"]}},
                {"generate_plan": {"plan": plan}},
                {"validate": {"validation_errors": []}},
            ]
        )
        service = make_service(graph)
        result_plan, meta = await service.plan_trip(make_request())

        assert result_plan.city == "杭州"
        assert "elapsed_ms" in meta
        assert "request_id" in meta
        assert meta["warnings"] == ["w1"]
        # warnings 也要写回 plan.meta 供前端展示
        assert result_plan.meta["warnings"] == ["w1"]

    async def test_raises_on_missing_plan(self) -> None:
        service = make_service(FakeGraph([{"resolve_city": {}}]))
        with pytest.raises(PlanGenerationError):
            await service.plan_trip(make_request())

    async def test_propagates_plan_generation_error(self) -> None:
        class FailingGraph(FakeGraph):
            async def ainvoke(self, initial):  # type: ignore[no-untyped-def]
                raise PlanGenerationError("bad")

        service = make_service(FailingGraph([]))
        with pytest.raises(PlanGenerationError):
            await service.plan_trip(make_request())

    async def test_wraps_unexpected_exception(self) -> None:
        class BoomGraph(FakeGraph):
            async def ainvoke(self, initial):  # type: ignore[no-untyped-def]
                raise RuntimeError("db down")

        service = make_service(BoomGraph([]))
        with pytest.raises(PlanGenerationError) as exc:
            await service.plan_trip(make_request())
        # 回归（SpecFuzz Bug #1）：不向客户端泄露原始 Python 异常字符串
        assert "db down" not in exc.value.message
        assert exc.value.internal_detail == {"error": "db down"}

    async def test_propagates_invalid_city_error_without_wrapping_as_502(self) -> None:
        """InvalidCityError (422) 必须原样透传，不能被包成 502 PlanGenerationError。"""
        from app.core.errors import InvalidCityError

        class InvalidCityGraph(FakeGraph):
            async def ainvoke(self, initial):  # type: ignore[no-untyped-def]
                raise InvalidCityError("无法解析城市「sample」", detail={"city": "sample"})

        service = make_service(InvalidCityGraph([]))
        with pytest.raises(InvalidCityError) as exc:
            await service.plan_trip(make_request())
        assert exc.value.status_code == 422


def _plan_stub():
    from app.models.schemas import Attraction, DayPlan, Location, TripPlan

    return TripPlan(
        city="杭州",
        start_date="2026-11-01",
        end_date="2026-11-02",
        days=[
            DayPlan(
                date="2026-11-01",
                day_index=0,
                description="d1",
                attractions=[
                    Attraction(
                        name="西湖", location=Location(longitude=120.1, latitude=30.2)
                    )
                ],
            ),
            DayPlan(date="2026-11-02", day_index=1, description="d2"),
        ],
    )
