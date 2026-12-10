"""旅行规划 API 路由（同步 / SSE 流式 / 健康检查）。"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import StreamingResponse

from ...config import get_settings
from ...core.errors import AppError
from ...core.logging import get_logger
from ...models.schemas import ErrorResponse, TripPlan, TripPlanResponse, TripRequest
from ...services.amap_service import get_amap_client
from ...services.trip_planner_service import TripPlannerService, get_trip_planner_service

logger = get_logger(__name__)
router = APIRouter(prefix="/trip", tags=["旅行规划"])


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post(
    "/plan",
    response_model=TripPlanResponse,
    summary="生成旅行计划",
    responses={422: {"model": ErrorResponse, "description": "参数校验失败或城市无法解析"}, 502: {"model": ErrorResponse}},
)
async def plan_trip(
    request: TripRequest,
    http_request: Request,
    service: TripPlannerService = Depends(get_trip_planner_service),
) -> TripPlanResponse:
    plan, meta = await service.plan_trip(request)
    return TripPlanResponse(success=True, message="旅行计划生成成功", data=plan, request_id=meta.get("request_id"))


@router.post(
    "/plan/stream",
    response_class=StreamingResponse,
    summary="流式生成旅行计划 (SSE)",
    responses={
        200: {"description": "SSE 事件流", "content": {"text/event-stream": {"schema": {"type": "string"}}}},
        422: {"model": ErrorResponse, "description": "参数校验失败"},
    },
)
async def plan_trip_stream(
    request: TripRequest,
    http_request: Request,
    service: TripPlannerService = Depends(get_trip_planner_service),
) -> StreamingResponse:
    req_id = getattr(http_request.state, "request_id", None)

    async def event_source() -> AsyncIterator[str]:
        try:
            async for item in service.stream_plan(request):
                yield _sse({"type": "result", "data": item.model_dump(mode="json")} if isinstance(item, TripPlan) else {"type": "progress", **item.to_dict()})
        except AppError as exc:
            yield _sse({"type": "error", "message": exc.message, "code": exc.code, "detail": exc.detail})
        except Exception:  # noqa: BLE001
            logger.exception("sse_stream_failed", extra={"request_id": req_id})
            yield _sse({"type": "error", "message": "行程生成服务暂时异常，请稍后重试", "code": "internal_error"})
        finally:
            yield "event: end\ndata: {}\n\n"

    return StreamingResponse(
        event_source(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


@router.get("/health", summary="旅行规划服务健康检查")
async def health_check(response: Response) -> dict[str, object]:
    s = get_settings()
    checks: dict[str, object] = {}
    ok = True
    if not s.amap_api_key:
        checks["amap"], ok = {"status": "error", "reason": "AMAP_API_KEY 未配置"}, False
    else:
        try:
            adcode, _, _ = await get_amap_client().resolve_city("北京")
            checks["amap"] = {"status": "ok", "sample_adcode": adcode}
        except AppError as exc:
            checks["amap"], ok = {"status": "error", "reason": exc.message}, False
        except Exception:  # noqa: BLE001
            checks["amap"], ok = {"status": "error", "reason": "上游地图服务不可用"}, False

    checks["llm"] = {"status": "ok" if s.llm_api_key else "error", "model": s.llm_model_id, "base_url": s.llm_base_url}
    checks["unsplash"] = {"status": "ok" if s.unsplash_access_key else "disabled"}
    ok = ok and bool(s.llm_api_key)
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unhealthy", "service": "trip-planner", "checks": checks}
    return {"status": "healthy", "service": "trip-planner", "checks": checks}
