"""FastAPI 主应用。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from ..config import get_settings
from ..core.logging import get_logger, setup_logging
from ..models.schemas import ErrorResponse
from ..services.amap_service import close_amap_client
from ..services.unsplash_service import close_unsplash_client
from .middleware import RateLimitMiddleware, RequestContextMiddleware, register_exception_handlers
from .routes import map as map_routes, poi, trip

settings = get_settings()
setup_logging(settings.log_level, settings.log_json)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    missing = [k for k, v in (("AMAP_API_KEY", settings.amap_api_key), ("LLM_API_KEY", settings.llm_api_key)) if not v]
    if missing:
        raise RuntimeError(f"缺少必需配置：{'、'.join(missing)}。请检查 backend/.env 文件。")
    try:
        yield
    finally:
        await close_amap_client()
        await close_unsplash_client()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="基于 LangGraph 与高德地图 REST API 的智能旅行规划助手 API。",
    lifespan=lifespan,
    responses={422: {"model": ErrorResponse, "description": "参数校验失败"}},
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)
_read_limit = settings.rate_limit_per_minute * 6 if settings.rate_limit_per_minute > 0 else 0
app.add_middleware(
    RateLimitMiddleware,
    limit=settings.rate_limit_per_minute,
    group_limits={"trip_plan": settings.rate_limit_per_minute, "map": _read_limit, "poi": _read_limit},
)
app.add_middleware(RequestContextMiddleware)
register_exception_handlers(app)

for r in (trip.router, poi.router, map_routes.router):
    app.include_router(r, prefix="/api")


@app.get("/", tags=["元信息"], summary="服务信息")
async def root() -> dict[str, str]:
    return {"name": settings.app_name, "version": settings.app_version, "status": "running", "docs": "/docs", "redoc": "/redoc", "engine": "langgraph"}


@app.get("/health", tags=["元信息"], summary="存活探针")
async def health() -> dict[str, str]:
    return {"status": "healthy", "service": settings.app_name, "version": settings.app_version}


@app.get("/ready", tags=["元信息"], summary="就绪探针")
async def ready() -> JSONResponse:
    problems = [f"{k} 未配置" for k, v in (("AMAP_API_KEY", settings.amap_api_key), ("LLM_API_KEY", settings.llm_api_key)) if not v]
    return JSONResponse(status_code=503 if problems else 200, content={"status": "not_ready", "problems": problems} if problems else {"status": "ready"})
