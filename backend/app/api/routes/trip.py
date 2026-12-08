"""旅行规划 API 路由。

包含：
- ``POST /api/trip/plan``          一次性返回完整行程
- ``POST /api/trip/plan/stream``   SSE 流式推送进度 + 最终结果
- ``GET  /api/trip/health``        健康检查（真实探测依赖，不伪造 healthy）
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import StreamingResponse

from ...config import get_settings
from ...core.errors import AppError
from ...core.logging import get_logger
from ...models.schemas import (
    ErrorResponse,
    TripPlan,
    TripPlanResponse,
    TripRequest,
)
from ...services.amap_service import get_amap_client
from ...services.trip_planner_service import TripPlannerService, get_trip_planner_service

logger = get_logger(__name__)

router = APIRouter(prefix="/trip", tags=["旅行规划"])


@router.post(
    "/plan",
    response_model=TripPlanResponse,
    summary="生成旅行计划",
    description="根据旅行需求调用 LangGraph 工作流生成完整行程",
    responses={
        422: {"model": ErrorResponse, "description": "参数校验失败或城市无法解析"},
        502: {"model": ErrorResponse, "description": "上游服务失败"},
    },
)
async def plan_trip(
    request: TripRequest,
    http_request: Request,
    service: TripPlannerService = Depends(get_trip_planner_service),
) -> TripPlanResponse:
    """生成旅行计划（一次性返回）。"""
    logger.info(
        "api_plan_trip",
        extra={
            "city": request.city,
            "days": request.travel_days,
            "request_id": getattr(http_request.state, "request_id", None),
        },
    )

    plan, meta = await service.plan_trip(request)

    return TripPlanResponse(
        success=True,
        message="旅行计划生成成功",
        data=plan,
        request_id=meta.get("request_id"),
    )


@router.post(
    "/plan/stream",
    response_class=StreamingResponse,
    summary="流式生成旅行计划 (SSE)",
    description=(
        "以 Server-Sent Events 推送真实进度，事件类型：\n"
        "- `progress`：阶段进度\n"
        "- `result`：最终行程\n"
        "- `error`：生成失败"
    ),
    responses={
        200: {
            "description": "SSE 事件流（progress / result / error / end）",
            "content": {
                "text/event-stream": {
                    "schema": {"type": "string"},
                }
            },
        },
        422: {"model": ErrorResponse, "description": "参数校验失败"},
    },
)
async def plan_trip_stream(
    request: TripRequest,
    http_request: Request,
    service: TripPlannerService = Depends(get_trip_planner_service),
) -> StreamingResponse:
    """流式生成旅行计划。"""
    request_id = getattr(http_request.state, "request_id", None)
    logger.info(
        "api_plan_trip_stream",
        extra={"city": request.city, "days": request.travel_days, "request_id": request_id},
    )

    async def event_source() -> AsyncIterator[str]:
        try:
            async for item in service.stream_plan(request):
                if isinstance(item, TripPlan):
                    payload = {
                        "type": "result",
                        "data": item.model_dump(mode="json"),
                    }
                else:
                    payload = {"type": "progress", **item.to_dict()}
                yield _sse(payload)
        except AppError as exc:
            yield _sse(
                {
                    "type": "error",
                    "message": exc.message,
                    "code": exc.code,
                    "detail": exc.detail,
                }
            )
        except Exception:  # noqa: BLE001
            logger.exception("sse_stream_failed", extra={"request_id": request_id})
            yield _sse(
                {
                    "type": "error",
                    "message": "行程生成服务暂时异常，请稍后重试",
                    "code": "internal_error",
                }
            )
        finally:
            yield "event: end\ndata: {}\n\n"

    return StreamingResponse(
        event_source(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            # 关闭 Nginx 缓冲，否则 SSE 会被攒批
            "X-Accel-Buffering": "no",
        },
    )


def _sse(payload: dict) -> str:
    """把字典编码为一条 SSE 消息。"""
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.get(
    "/health",
    summary="旅行规划服务健康检查",
    description="真实探测高德与 LLM 配置是否可用",
)
async def health_check(response: Response) -> dict[str, object]:
    """健康检查。"""
    settings = get_settings()

    checks: dict[str, object] = {}
    ok = True

    # 1) 高德配置 + 真实连通性
    if not settings.amap_api_key:
        checks["amap"] = {"status": "error", "reason": "AMAP_API_KEY 未配置"}
        ok = False
    else:
        client = get_amap_client()
        try:
            adcode, _, _ = await client.resolve_city("北京")
            checks["amap"] = {"status": "ok", "sample_adcode": adcode}
        except AppError as exc:
            checks["amap"] = {"status": "error", "reason": exc.message}
            ok = False
        except Exception:  # noqa: BLE001
            logger.exception("trip_health_amap_failed")
            checks["amap"] = {"status": "error", "reason": "上游地图服务不可用"}
            ok = False

    # 2) LLM 配置（不做真实调用，避免健康检查消耗 token）
    checks["llm"] = {
        "status": "ok" if settings.llm_api_key else "error",
        "model": settings.llm_model_id,
        "base_url": settings.llm_base_url,
    }
    if not settings.llm_api_key:
        ok = False

    # 3) Unsplash（可选依赖）
    checks["unsplash"] = {
        "status": "ok" if settings.unsplash_access_key else "disabled",
    }

    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unhealthy", "service": "trip-planner", "checks": checks}

    return {"status": "healthy", "service": "trip-planner", "checks": checks}
