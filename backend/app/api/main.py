"""FastAPI 主应用。

与旧实现的差异：
- 用 ``lifespan`` 上下文管理器替代已废弃的 ``@app.on_event``。
- 日志改用 ``logging``（原 ``print(f"🚀 ...")`` 在 GBK 控制台会 UnicodeEncodeError）。
- 注册统一异常处理器与请求 ID 中间件，全局 422 契约统一为 ``ErrorResponse``。
- 按接口分组限流并豁免全部健康检查探针。
- 关停时正确释放 httpx 连接池。
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from ..config import get_settings
from ..core.logging import get_logger, setup_logging
from ..models.schemas import ErrorResponse
from ..services.amap_service import close_amap_client
from ..services.unsplash_service import close_unsplash_client
from .middleware import (
    RateLimitMiddleware,
    RequestContextMiddleware,
    register_exception_handlers,
)
from .routes import map as map_routes
from .routes import poi, trip

settings = get_settings()
setup_logging(settings.log_level, settings.log_json)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """应用生命周期：启动校验配置，关停释放资源。"""
    logger.info(
        "app_starting",
        extra={
            "app": settings.app_name,
            "version": settings.app_version,
            "llm_model": settings.llm_model_id,
            "amap_configured": bool(settings.amap_api_key),
            "unsplash_configured": bool(settings.unsplash_access_key),
        },
    )

    missing = []
    if not settings.amap_api_key:
        missing.append("AMAP_API_KEY")
    if not settings.llm_api_key:
        missing.append("LLM_API_KEY")
    if missing:
        logger.error(
            "config_missing",
            extra={"missing": missing, "env_file": str(settings.model_config.get("env_file"))},
        )
        raise RuntimeError(
            f"缺少必需配置：{'、'.join(missing)}。请检查 backend/.env 文件。"
        )

    logger.info("app_started", extra={"docs": "/docs"})
    try:
        yield
    finally:
        await close_amap_client()
        await close_unsplash_client()
        logger.info("app_stopped")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "基于 LangGraph 多节点工作流的智能旅行规划助手 API。\n\n"
        "真实数据来自高德地图 REST API，行程编排由大模型完成。"
    ),
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    # 覆盖 FastAPI 默认的 HTTPValidationError，使所有接口的 422 契约与统一 ErrorResponse 一致
    responses={
        422: {"model": ErrorResponse, "description": "参数校验失败"},
    },
)

# 中间件顺序：后添加的先执行。
# RequestContext 在最外层，保证限流拒绝的响应也带 X-Request-ID。
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,  # 无 Cookie 认证，关闭可避免与显式 origins 的冲突
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)
_read_rate_limit = (
    settings.rate_limit_per_minute * 6 if settings.rate_limit_per_minute > 0 else 0
)
app.add_middleware(
    RateLimitMiddleware,
    limit=settings.rate_limit_per_minute,
    group_limits={
        "trip_plan": settings.rate_limit_per_minute,
        "map": _read_rate_limit,
        "poi": _read_rate_limit,
    },
)
app.add_middleware(RequestContextMiddleware)

register_exception_handlers(app)

app.include_router(trip.router, prefix="/api")
app.include_router(poi.router, prefix="/api")
app.include_router(map_routes.router, prefix="/api")


@app.get("/", tags=["元信息"], summary="服务信息")
async def root() -> dict[str, str]:
    """根路径，返回服务基本信息。"""
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "status": "running",
        "docs": "/docs",
        "redoc": "/redoc",
        "engine": "langgraph",
    }


@app.get("/health", tags=["元信息"], summary="存活探针")
async def health() -> dict[str, str]:
    """轻量存活探针（不探测外部依赖）。"""
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
    }


@app.get("/ready", tags=["元信息"], summary="就绪探针")
async def ready(request: Request) -> JSONResponse:
    """就绪探针：检查必需配置是否齐备。"""
    problems: list[str] = []
    if not settings.amap_api_key:
        problems.append("AMAP_API_KEY 未配置")
    if not settings.llm_api_key:
        problems.append("LLM_API_KEY 未配置")

    if problems:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "problems": problems},
        )
    return JSONResponse(status_code=200, content={"status": "ready"})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.api.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
    )
