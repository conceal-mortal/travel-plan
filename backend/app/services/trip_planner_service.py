"""行程规划服务层。

把 LangGraph 工作流的执行封装成服务接口，API 层只依赖本模块，
不直接接触图结构，便于替换编排引擎或加缓存/限流/埋点。
"""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from ..agents.graph import get_compiled_graph
from ..agents.state import build_initial_state
from ..core.errors import AppError, PlanGenerationError
from ..core.logging import get_logger
from ..models.schemas import TripPlan, TripRequest

logger = get_logger(__name__)


@dataclass(slots=True)
class ProgressEvent:
    """工作流进度事件（用于 SSE 推送）。"""

    stage: str
    message: str
    progress: int  # 0-100
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "message": self.message,
            "progress": self.progress,
            "data": self.data,
        }


# 节点 -> (中文阶段名, 进度百分比)
#
# 注意：fetch_attractions / fetch_hotels / fetch_weather 三者在 LangGraph 里
# 属于同一个 superstep 并行执行，完成顺序不确定。因此它们不各占一个固定
# 百分比（否则进度会倒退），而是按"本组已完成个数"共同推进 25% -> 70%。
_STAGE_META: dict[str, tuple[str, int]] = {
    "resolve_city": ("解析目的地城市", 10),
    "generate_plan": ("AI 编排行程", 80),
    "validate": ("校验行程", 95),
    "fail": ("生成失败", 100),
}

# 并行检索组的阶段名 -> 展示文案（顺序仅用于文案，不代表执行顺序）
_PARALLEL_STAGES: dict[str, str] = {
    "fetch_attractions": "检索景点数据",
    "fetch_hotels": "检索酒店数据",
    "fetch_weather": "查询天气预报",
}

_PARALLEL_BASE = 25    # 并行组起始进度
_PARALLEL_SPAN = 45    # 并行组总跨度（25 -> 70）


class TripPlannerService:
    """行程规划服务。"""

    def __init__(self) -> None:
        self._graph = get_compiled_graph()

    # ------------------------------------------------------------------
    # 同步式调用（一次性返回完整结果）
    # ------------------------------------------------------------------
    async def plan_trip(self, request: TripRequest) -> tuple[TripPlan, dict[str, Any]]:
        """生成行程，返回 ``(计划, 运行元数据)``。"""
        request_id = uuid.uuid4().hex[:12]
        started = time.perf_counter()

        initial = build_initial_state(
            city=request.city,
            start_date=request.start_date,
            end_date=request.end_date,
            transportation=request.transportation,
            accommodation=request.accommodation,
            preferences=request.preferences,
            free_text_input=request.free_text_input,
            request_id=request_id,
        )

        logger.info(
            "plan_trip_started",
            extra={
                "request_id": request_id,
                "city": request.city,
                "days": request.travel_days,
            },
        )

        try:
            final_state = await self._graph.ainvoke(initial)
        except AppError:
            raise
        except Exception as exc:  # noqa: BLE001 - 图执行异常统一转换，绝不泄露内部 Python 异常原文
            logger.exception("plan_trip_graph_failed", extra={"request_id": request_id})
            raise PlanGenerationError(
                "行程生成服务暂时异常，请稍后重试",
                detail={"request_id": request_id},
                internal_detail={"error": str(exc)},
            ) from exc

        plan = final_state.get("plan")
        if plan is None:
            raise PlanGenerationError(
                "工作流未产出行程计划",
                detail={"request_id": request_id},
            )

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        meta = {
            "request_id": request_id,
            "elapsed_ms": elapsed_ms,
            "warnings": final_state.get("warnings") or [],
        }

        # 把 warnings 与耗时写回计划元数据，前端可直接展示
        plan.meta = {
            **(plan.meta or {}),
            "warnings": meta["warnings"],
            "elapsed_ms": elapsed_ms,
        }

        logger.info(
            "plan_trip_finished",
            extra={
                "request_id": request_id,
                "elapsed_ms": elapsed_ms,
                "days": len(plan.days),
                "warnings": len(meta["warnings"]),
            },
        )
        return plan, meta

    # ------------------------------------------------------------------
    # 流式调用（SSE 推送进度）
    # ------------------------------------------------------------------
    async def stream_plan(
        self, request: TripRequest
    ) -> AsyncIterator[ProgressEvent | TripPlan]:
        """以事件流方式生成行程。

        依次 yield :class:`ProgressEvent`，最后 yield 一个 :class:`TripPlan`。
        调用方（路由层）负责把事件序列化为 SSE。
        """
        request_id = uuid.uuid4().hex[:12]
        started = time.perf_counter()

        initial = build_initial_state(
            city=request.city,
            start_date=request.start_date,
            end_date=request.end_date,
            transportation=request.transportation,
            accommodation=request.accommodation,
            preferences=request.preferences,
            free_text_input=request.free_text_input,
            request_id=request_id,
        )

        yield ProgressEvent(
            stage="start",
            message="已接收请求，开始规划",
            progress=2,
            data={"request_id": request_id},
        )

        final_state: dict[str, Any] = dict(initial)
        seen: set[str] = set()
        # 三个检索节点是并行执行的，完成顺序不确定（可能先回来 weather 再回来
        # attractions）。若按完成顺序直接推进度条，前端会出现 55% -> 30% 的倒退。
        # 这里用单调递增的进度，并单独记录"已完成的阶段名"供前端展示。
        progress = 2

        try:
            # stream_mode="updates" 会在每个节点完成后产出 {node_name: 增量}
            async for chunk in self._graph.astream(initial, stream_mode="updates"):
                for node_name, update in chunk.items():
                    if node_name in _PARALLEL_STAGES and node_name not in seen:
                        seen.add(node_name)
                        done = len(seen & set(_PARALLEL_STAGES))
                        progress = max(
                            progress,
                            _PARALLEL_BASE + _PARALLEL_SPAN * done // len(_PARALLEL_STAGES),
                        )
                        yield ProgressEvent(
                            stage=node_name,
                            message=_PARALLEL_STAGES[node_name],
                            progress=progress,
                            data={"completed": sorted(seen)},
                        )
                    elif node_name in _STAGE_META and node_name not in seen:
                        seen.add(node_name)
                        label, pct = _STAGE_META[node_name]
                        progress = max(progress, pct)
                        yield ProgressEvent(
                            stage=node_name,
                            message=label,
                            progress=progress,
                            data={"completed": sorted(seen)},
                        )
                    if isinstance(update, dict):
                        final_state.update(update)
        except AppError as exc:
            yield ProgressEvent(
                stage="error", message=exc.message, progress=100
            )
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
            raise PlanGenerationError(
                "工作流未产出行程计划", detail={"request_id": request_id}
            )

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        plan.meta = {
            **(plan.meta or {}),
            "warnings": final_state.get("warnings") or [],
            "elapsed_ms": elapsed_ms,
            "request_id": request_id,
        }

        yield ProgressEvent(
            stage="done",
            message=f"行程生成完成，用时 {elapsed_ms / 1000:.1f} 秒",
            progress=100,
            data={"elapsed_ms": elapsed_ms},
        )
        yield plan


_service: TripPlannerService | None = None


def get_trip_planner_service() -> TripPlannerService:
    """获取全局服务实例（惰性创建）。"""
    global _service
    if _service is None:
        _service = TripPlannerService()
    return _service


def reset_trip_planner_service() -> None:
    """重置服务实例（测试用）。"""
    global _service
    _service = None
