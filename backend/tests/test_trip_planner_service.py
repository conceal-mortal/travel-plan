"""行程规划服务层测试：SSE 进度单调性、错误传播与缓存命中。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import date
from typing import Any

import pytest

from app.core.errors import InvalidCityError, PlanGenerationError
from app.models.schemas import Attraction, DayPlan, Location, TripPlan, TripRequest
from app.services.trip_planner_service import (
    ProgressEvent, TripPlannerService, _PARALLEL_BASE, _PARALLEL_SPAN, _PARALLEL_STAGES, _STAGE_META,
)


class FakeGraph:
    def __init__(self, chunks: list[dict[str, Any]], *, plan: Any = None) -> None:
        self._chunks = [dict(c) for c in chunks]
        if plan is not None:
            for chunk in self._chunks:
                if "generate_plan" in chunk and isinstance(chunk["generate_plan"], dict):
                    chunk["generate_plan"].setdefault("plan", plan)
                    break
            else:
                self._chunks.append({"generate_plan": {"plan": plan}})

    async def astream(self, initial: dict[str, Any], stream_mode: str = "updates") -> AsyncIterator[dict[str, Any]]:
        for chunk in self._chunks:
            yield chunk

    async def ainvoke(self, initial: dict[str, Any]) -> dict[str, Any]:
        state = dict(initial)
        for chunk in self._chunks:
            for update in chunk.values():
                if isinstance(update, dict):
                    state.update(update)
        return state


def make_request() -> TripRequest:
    return TripRequest(city="杭州", start_date=date(2026, 11, 1), end_date=date(2026, 11, 2), preferences=["自然风光"])


def make_service(graph: FakeGraph) -> TripPlannerService:
    service = TripPlannerService.__new__(TripPlannerService)
    service._graph = graph  # type: ignore[attr-defined]
    return service


def _plan_stub() -> TripPlan:
    return TripPlan(
        city="杭州", start_date="2026-11-01", end_date="2026-11-02",
        days=[
            DayPlan(date="2026-11-01", day_index=0, description="d1", attractions=[Attraction(name="西湖", location=Location(longitude=120.1, latitude=30.2))]),
            DayPlan(date="2026-11-02", day_index=1, description="d2"),
        ],
    )


class TestProgressEvent:
    def test_to_dict(self) -> None:
        assert ProgressEvent(stage="x", message="y", progress=50, data={"k": 1}).to_dict() == {"stage": "x", "message": "y", "progress": 50, "data": {"k": 1}}

    def test_default_data_is_not_shared(self) -> None:
        a, b = ProgressEvent(stage="a", message="", progress=1), ProgressEvent(stage="b", message="", progress=2)
        a.data["x"] = 1
        assert b.data == {}


class TestStreamPlanProgress:
    async def test_progress_is_monotonic_even_when_parallel_out_of_order(self) -> None:
        graph = FakeGraph([
            {"resolve_city": {"adcode": "330100"}}, {"fetch_hotels": {"hotels": []}},
            {"fetch_weather": {"weather": []}}, {"fetch_attractions": {"attractions": []}},
            {"generate_plan": {}}, {"validate": {"validation_errors": []}},
        ], plan=_plan_stub())
        events = [e async for e in make_service(graph).stream_plan(make_request())]
        progresses = [e.progress for e in events if isinstance(e, ProgressEvent)]
        assert progresses == sorted(progresses) and progresses[-1] == 100

    async def test_parallel_stages_share_progress_budget(self) -> None:
        graph = FakeGraph([
            {"resolve_city": {}}, {"fetch_attractions": {}}, {"fetch_hotels": {}},
            {"fetch_weather": {}}, {"generate_plan": {}}, {"validate": {"validation_errors": []}},
        ], plan=_plan_stub())
        by_stage = {e.stage: e.progress async for e in make_service(graph).stream_plan(make_request()) if isinstance(e, ProgressEvent)}
        assert by_stage["resolve_city"] == 10 and by_stage["generate_plan"] == 80 and by_stage["validate"] == 95 and by_stage["done"] == 100
        assert by_stage["fetch_attractions"] == _PARALLEL_BASE + _PARALLEL_SPAN // 3
        assert by_stage["fetch_hotels"] == _PARALLEL_BASE + _PARALLEL_SPAN * 2 // 3
        assert by_stage["fetch_weather"] == _PARALLEL_BASE + _PARALLEL_SPAN

    async def test_parallel_stage_progress_independent_of_completion_order(self) -> None:
        for order in (["fetch_attractions", "fetch_hotels", "fetch_weather"], ["fetch_weather", "fetch_attractions", "fetch_hotels"], ["fetch_hotels", "fetch_weather", "fetch_attractions"]):
            graph = FakeGraph([{"resolve_city": {}}] + [{n: {}} for n in order] + [{"generate_plan": {}}, {"validate": {"validation_errors": []}}], plan=_plan_stub())
            progresses = [e.progress async for e in make_service(graph).stream_plan(make_request()) if isinstance(e, ProgressEvent)]
            assert progresses == sorted(progresses)

    async def test_emits_start_event_first(self) -> None:
        graph = FakeGraph([{"resolve_city": {}}, {"generate_plan": {}}, {"validate": {"validation_errors": []}}], plan=_plan_stub())
        first = [e async for e in make_service(graph).stream_plan(make_request())][0]
        assert isinstance(first, ProgressEvent) and first.stage == "start" and first.progress == 2

    async def test_yields_plan_last(self) -> None:
        graph = FakeGraph([{"resolve_city": {}}, {"generate_plan": {}}, {"validate": {"validation_errors": []}}], plan=_plan_stub())
        assert not isinstance([e async for e in make_service(graph).stream_plan(make_request())][-1], ProgressEvent)

    async def test_stage_meta_has_no_parallel_entries(self) -> None:
        assert not (set(_PARALLEL_STAGES) & set(_STAGE_META))

    async def test_completed_list_grows(self) -> None:
        graph = FakeGraph([
            {"resolve_city": {}}, {"fetch_attractions": {}}, {"fetch_hotels": {}},
            {"fetch_weather": {}}, {"generate_plan": {}}, {"validate": {"validation_errors": []}},
        ], plan=_plan_stub())
        events = [e async for e in make_service(graph).stream_plan(make_request()) if isinstance(e, ProgressEvent)]
        sizes = [len(e.data["completed"]) for e in events if "completed" in e.data]
        validate_event = next(e for e in events if e.stage == "validate")
        assert sizes == sorted(sizes) and set(_PARALLEL_STAGES) <= set(validate_event.data["completed"])


class TestStreamPlanErrors:
    async def test_propagates_plan_generation_error(self) -> None:
        class FailingGraph(FakeGraph):
            async def astream(self, initial, stream_mode="updates"):
                yield {"resolve_city": {}}
                raise PlanGenerationError("没有景点", detail={"x": 1})

        events: list[Any] = []
        with pytest.raises(PlanGenerationError):
            async for event in make_service(FailingGraph([])).stream_plan(make_request()):
                events.append(event)
        assert any(isinstance(e, ProgressEvent) and e.stage == "error" for e in events)

    async def test_wraps_unexpected_exception(self) -> None:
        class BoomGraph(FakeGraph):
            async def astream(self, initial, stream_mode="updates"):
                yield {"resolve_city": {}}
                raise RuntimeError("boom")

        with pytest.raises(PlanGenerationError) as exc:
            async for _ in make_service(BoomGraph([])).stream_plan(make_request()):
                pass
        assert "boom" not in exc.value.message and exc.value.internal_detail == {"error": "boom"}

    async def test_raises_when_no_plan_produced(self) -> None:
        with pytest.raises(PlanGenerationError):
            async for _ in make_service(FakeGraph([{"resolve_city": {}}, {"validate": {"validation_errors": []}}], plan=None)).stream_plan(make_request()):
                pass


class TestPlanTrip:
    async def test_returns_plan_and_meta(self) -> None:
        graph = FakeGraph([{"resolve_city": {}}, {"fetch_attractions": {"warnings": ["w1"]}}, {"generate_plan": {"plan": _plan_stub()}}, {"validate": {"validation_errors": []}}])
        plan, meta = await make_service(graph).plan_trip(make_request())
        assert plan.city == "杭州" and "elapsed_ms" in meta and "request_id" in meta
        assert meta["warnings"] == ["w1"] and plan.meta["warnings"] == ["w1"]

    async def test_raises_on_missing_plan(self) -> None:
        with pytest.raises(PlanGenerationError):
            await make_service(FakeGraph([{"resolve_city": {}}])).plan_trip(make_request())

    async def test_propagates_plan_generation_error(self) -> None:
        class FailingGraph(FakeGraph):
            async def ainvoke(self, initial): raise PlanGenerationError("bad")
        with pytest.raises(PlanGenerationError):
            await make_service(FailingGraph([])).plan_trip(make_request())

    async def test_wraps_unexpected_exception(self) -> None:
        class BoomGraph(FakeGraph):
            async def ainvoke(self, initial): raise RuntimeError("db down")
        with pytest.raises(PlanGenerationError) as exc:
            await make_service(BoomGraph([])).plan_trip(make_request())
        assert "db down" not in exc.value.message and exc.value.internal_detail == {"error": "db down"}

    async def test_propagates_invalid_city_error_without_wrapping_as_502(self) -> None:
        class InvalidCityGraph(FakeGraph):
            async def ainvoke(self, initial): raise InvalidCityError("无法解析城市「sample」", detail={"city": "sample"})
        with pytest.raises(InvalidCityError) as exc:
            await make_service(InvalidCityGraph([])).plan_trip(make_request())
        assert exc.value.status_code == 422

    async def test_plan_trip_and_stream_hit_cache_on_repeat(self) -> None:
        calls = 0

        class CountingGraph(FakeGraph):
            async def ainvoke(self, initial):
                nonlocal calls
                calls += 1
                return await super().ainvoke(initial)

        service = make_service(CountingGraph([{"generate_plan": {"plan": _plan_stub()}}]))
        p1, m1 = await service.plan_trip(make_request())
        p2, m2 = await service.plan_trip(make_request())
        assert calls == 1 and m1["cache_hit"] is False and m2["cache_hit"] is True and p1.city == p2.city == "杭州"
        p2.city = "已修改"
        p3, _ = await service.plan_trip(make_request())
        assert p3.city == "杭州"
        streamed = [e async for e in service.stream_plan(make_request())]
        assert calls == 1 and streamed[-1].meta["cache_hit"] is True
