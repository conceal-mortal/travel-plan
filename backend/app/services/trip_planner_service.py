"""行程规划服务层（封装 LangGraph 工作流，内置 LRU+TTL 结果缓存与 Singleflight）。"""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from ..agents.graph import get_compiled_graph
from ..agents.state import build_initial_state
from ..core.cache import AsyncTTLCache, _MISSING
from ..core.errors import AppError, PlanGenerationError
from ..core.logging import get_logger
from ..models.schemas import TripPlan, TripRequest

logger = get_logger(__name__)


@dataclass(slots=True)
class ProgressEvent:
    stage: str
    message: str
    progress: int
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"stage": self.stage, "message": self.message, "progress": self.progress, "data": self.data}


_STAGE_META: dict[str, tuple[str, int]] = {
    "resolve_city": ("解析目的地城市", 10),
    "generate_plan": ("AI 编排行程", 80),
    "validate": ("校验行程", 95),
    "fail": ("生成失败", 100),
}
_PARALLEL_STAGES: dict[str, str] = {
    "fetch_attractions": "检索景点数据",
    "fetch_hotels": "检索酒店数据",
    "fetch_weather": "查询天气预报",
}
_PARALLEL_BASE = 25
_PARALLEL_SPAN = 45


def _plan_cache_key(req: TripRequest) -> tuple[Any, ...]:
    return (
        req.city.strip(),
        req.start_date.isoformat(),
        req.end_date.isoformat(),
        req.transportation.strip(),
        req.accommodation.strip(),
        tuple(sorted(p.strip() for p in req.preferences if p.strip())),
        req.free_text_input.strip(),
    )


class TripPlannerService:
    def __init__(self) -> None:
        self._graph = get_compiled_graph()
        self._plan_cache: AsyncTTLCache[tuple[Any, ...], tuple[TripPlan, list[str]]] = AsyncTTLCache(
            maxsize=128, ttl=1800.0
        )

    def _cache(self) -> AsyncTTLCache[tuple[Any, ...], tuple[TripPlan, list[str]]]:
        cache = getattr(self, "_plan_cache", None)
        if cache is None:
            cache = AsyncTTLCache(maxsize=128, ttl=1800.0)
            self._plan_cache = cache
        return cache

    @staticmethod
    def _build_initial(request: TripRequest, request_id: str) -> dict[str, Any]:
        return build_initial_state(
            city=request.city,
            start_date=request.start_date,
            end_date=request.end_date,
            transportation=request.transportation,
            accommodation=request.accommodation,
            preferences=request.preferences,
            free_text_input=request.free_text_input,
            request_id=request_id,
        )

    async def plan_trip(self, request: TripRequest) -> tuple[TripPlan, dict[str, Any]]:
        request_id = uuid.uuid4().hex[:12]
        started = time.perf_counter()
        cache = self._cache()
        key = _plan_cache_key(request)

        cached = cache.get(key)
        if cached is not _MISSING:
            cached_plan, cached_warnings = cached  # type: ignore[misc]
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            plan = cached_plan.model_copy(deep=True)
            plan.meta = {**(plan.meta or {}), "warnings": list(cached_warnings), "elapsed_ms": elapsed_ms, "cache_hit": True, "request_id": request_id}
            return plan, {"request_id": request_id, "elapsed_ms": elapsed_ms, "warnings": list(cached_warnings), "cache_hit": True}

        async def _execute() -> tuple[TripPlan, list[str]]:
            initial = self._build_initial(request, request_id)
            try:
                final_state = await self._graph.ainvoke(initial)
            except AppError:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.exception("plan_trip_graph_failed", extra={"request_id": request_id})
                raise PlanGenerationError(
                    "行程生成服务暂时异常，请稍后重试",
                    detail={"request_id": request_id},
                    internal_detail={"error": str(exc)},
                ) from exc
            p = final_state.get("plan")
            if p is None:
                raise PlanGenerationError("工作流未产出行程计划", detail={"request_id": request_id})
            return p, list(final_state.get("warnings") or [])

        raw_plan, warnings = await cache.get_or_load(key, _execute)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        plan = raw_plan.model_copy(deep=True)
        plan.meta = {**(plan.meta or {}), "warnings": warnings, "elapsed_ms": elapsed_ms, "cache_hit": False, "request_id": request_id}
        return plan, {"request_id": request_id, "elapsed_ms": elapsed_ms, "warnings": warnings, "cache_hit": False}

    async def stream_plan(self, request: TripRequest) -> AsyncIterator[ProgressEvent | TripPlan]:
        request_id = uuid.uuid4().hex[:12]
        started = time.perf_counter()
        cache = self._cache()
        key = _plan_cache_key(request)

        yield ProgressEvent(stage="start", message="已接收请求，开始规划", progress=2, data={"request_id": request_id})

        cached = cache.get(key)
        if cached is not _MISSING:
            cached_plan, cached_warnings = cached  # type: ignore[misc]
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            plan = cached_plan.model_copy(deep=True)
            plan.meta = {**(plan.meta or {}), "warnings": list(cached_warnings), "elapsed_ms": elapsed_ms, "cache_hit": True, "request_id": request_id}
            yield ProgressEvent(stage="done", message="命中缓存，行程已瞬间就绪", progress=100, data={"elapsed_ms": elapsed_ms, "cache_hit": True})
            yield plan
            return

        initial = self._build_initial(request, request_id)
        final_state: dict[str, Any] = dict(initial)
        seen: set[str] = set()
        progress = 2

        try:
            async for chunk in self._graph.astream(initial, stream_mode="updates"):
                for node_name, update in chunk.items():
                    if node_name in _PARALLEL_STAGES and node_name not in seen:
                        seen.add(node_name)
                        done = len(seen & set(_PARALLEL_STAGES))
                        progress = max(progress, _PARALLEL_BASE + _PARALLEL_SPAN * done // len(_PARALLEL_STAGES))
                        yield ProgressEvent(stage=node_name, message=_PARALLEL_STAGES[node_name], progress=progress, data={"completed": sorted(seen)})
                    elif node_name in _STAGE_META and node_name not in seen:
                        seen.add(node_name)
                        label, pct = _STAGE_META[node_name]
                        progress = max(progress, pct)
                        yield ProgressEvent(stage=node_name, message=label, progress=progress, data={"completed": sorted(seen)})
                    if isinstance(update, dict):
                        final_state.update(update)
        except AppError as exc:
            yield ProgressEvent(stage="error", message=exc.message, progress=100)
            raise
        except Exception as exc:  # noqa: BLE001
            logger.exception("stream_plan_failed", extra={"request_id": request_id})
            raise PlanGenerationError(
                "行程生成服务暂时异常，请稍后重试",
                detail={"request_id": request_id},
                internal_detail={"error": str(exc)},
            ) from exc

        plan = final_state.get("plan")
        if plan is None:
            raise PlanGenerationError("工作流未产出行程计划", detail={"request_id": request_id})

        warnings = list(final_state.get("warnings") or [])
        cache.set(key, (plan.model_copy(deep=True), warnings))
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        plan.meta = {**(plan.meta or {}), "warnings": warnings, "elapsed_ms": elapsed_ms, "cache_hit": False, "request_id": request_id}
        yield ProgressEvent(stage="done", message=f"行程生成完成，用时 {elapsed_ms / 1000:.1f} 秒", progress=100, data={"elapsed_ms": elapsed_ms})
        yield plan


_service: TripPlannerService | None = None


def get_trip_planner_service() -> TripPlannerService:
    global _service
    if _service is None:
        _service = TripPlannerService()
    return _service


def reset_trip_planner_service() -> None:
    global _service
    _service = None
