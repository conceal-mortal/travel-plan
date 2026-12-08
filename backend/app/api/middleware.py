"""API 中间件：请求 ID 追踪、分组限流与统一异常处理。

统一异常处理确保：
- :class:`AppError` 子类自动映射到语义正确的 HTTP 状态码；
- FastAPI 的 ``RequestValidationError`` (422) 与 ``HTTPException`` (404/405 等)
  同样统一输出 :class:`app.models.schemas.ErrorResponse` 结构，与 OpenAPI 契约严格一致；
- 内部异常与第三方上游路径/错误码仅记录服务端日志，不向客户端泄露。
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections import deque

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from ..core.errors import AppError
from ..core.logging import get_logger

logger = get_logger(__name__)

_HTTP_STATUS_CODES: dict[int, tuple[str, str]] = {
    400: ("bad_request", "请求参数错误"),
    401: ("unauthorized", "未授权访问"),
    403: ("forbidden", "无权访问该资源"),
    404: ("not_found", "请求的资源不存在"),
    405: ("method_not_allowed", "不支持的请求方法"),
    422: ("validation_error", "参数校验失败"),
    429: ("rate_limited", "请求过于频繁，请稍后重试"),
    503: ("service_unavailable", "服务暂不可用，请稍后重试"),
}


class RequestContextMiddleware(BaseHTTPMiddleware):
    """为每个请求生成 request_id，并记录耗时。"""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        request.state.request_id = request_id
        started = time.perf_counter()

        response = await call_next(request)

        elapsed_ms = (time.perf_counter() - started) * 1000
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "http_request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "elapsed_ms": round(elapsed_ms, 1),
            },
        )
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """按客户端 IP + 接口分组的滑动窗口限流。

    设计要点：
    1. 放行全部健康检查与元信息端点（``/health``、``/ready``、``/docs``、
       ``/api/*/health``），避免业务流量或异常请求连坐打挂监控探针。
    2. 按业务开销隔离限流桶：耗费 LLM 与多路高德并发的行程规划接口
       （``trip_plan``）与只读查询接口（``map`` / ``poi``）互不影响。
    3. ``trip_plan`` 分组在参数校验阶段即返回 422 时退回配额，避免少量
       无效表单请求消耗真实用户的生成额度。
    """

    def __init__(
        self,
        app: object,
        *,
        limit: int,
        window_seconds: float = 60.0,
        group_limits: dict[str, int] | None = None,
    ) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self._limit = max(0, int(limit))
        self._window = window_seconds
        self._group_limits: dict[str, int] = {
            k: max(0, int(v)) for k, v in (group_limits or {}).items()
        }
        self._hits: dict[tuple[str, str], deque[float]] = {}
        self._lock = asyncio.Lock()

    @staticmethod
    def _is_exempt(path: str) -> bool:
        if not path.startswith("/api/"):
            return True
        # 放行所有子服务的健康检查端点（如 /api/trip/health、/api/map/health）
        normalized = path.rstrip("/")
        if normalized.endswith("/health"):
            return True
        return False

    @staticmethod
    def _resolve_group(path: str) -> str:
        if path.startswith("/api/trip/plan"):
            return "trip_plan"
        if path.startswith("/api/map/"):
            return "map"
        if path.startswith("/api/poi/"):
            return "poi"
        return "default"

    def _effective_limit(self, group: str) -> int:
        if group in self._group_limits:
            return self._group_limits[group]
        return self._limit

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        path = request.url.path
        if self._is_exempt(path):
            return await call_next(request)

        group = self._resolve_group(path)
        group_limit = self._effective_limit(group)
        if group_limit <= 0:
            return await call_next(request)

        client = request.client.host if request.client else "unknown"
        bucket_key = (client, group)
        now = time.monotonic()

        async with self._lock:
            bucket = self._hits.get(bucket_key)
            if bucket is None:
                bucket = deque()
                self._hits[bucket_key] = bucket
            cutoff = now - self._window
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= group_limit:
                retry_after = max(1, int(bucket[0] + self._window - now) + 1)
                logger.warning(
                    "rate_limited",
                    extra={
                        "request_id": getattr(request.state, "request_id", None),
                        "client": client,
                        "group": group,
                        "path": path,
                        "limit": group_limit,
                        "retry_after": retry_after,
                    },
                )
                return JSONResponse(
                    status_code=429,
                    headers={"Retry-After": str(retry_after)},
                    content={
                        "success": False,
                        "code": "rate_limited",
                        "message": (
                            f"请求过于频繁，每分钟最多 {group_limit} 次，"
                            f"请 {retry_after} 秒后重试"
                        ),
                        "detail": None,
                        "request_id": getattr(request.state, "request_id", None),
                    },
                )

            bucket.append(now)
            # 顺手回收已清空的桶，避免长期运行时无限增长
            if len(self._hits) > 1024:
                for key in [k for k, v in self._hits.items() if not v]:
                    del self._hits[key]

        response = await call_next(request)

        # 高成本行程规划接口若在参数校验阶段（422）即被拦截，未实际消耗上游配额，退回本次计数
        if group == "trip_plan" and response.status_code == 422:
            async with self._lock:
                bucket = self._hits.get(bucket_key)
                if bucket:
                    try:
                        bucket.remove(now)
                    except ValueError:
                        pass

        return response


def _format_validation_error(exc: RequestValidationError) -> str:
    """将 Pydantic / FastAPI 校验错误整理为对前端友好的单句提示。"""
    errors = exc.errors()
    if not errors:
        return "请求参数校验失败"

    first = errors[0]
    raw_msg = str(first.get("msg") or "参数不合法").strip()
    if raw_msg.startswith("Value error, "):
        raw_msg = raw_msg[len("Value error, ") :].strip()

    loc = [
        str(part)
        for part in (first.get("loc") or ())
        if part not in ("body", "query", "path")
    ]
    if loc and raw_msg.lower() in {"field required", "missing"}:
        return f"缺少必填参数：{'.'.join(loc)}"
    if loc and not any(part in raw_msg for part in loc):
        return f"参数 {'.'.join(loc)} 校验失败：{raw_msg}"
    return raw_msg


def register_exception_handlers(app: FastAPI) -> None:
    """注册全局异常处理器，确保所有错误响应符合 ErrorResponse 契约。"""

    @app.exception_handler(AppError)
    async def _handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        logger.warning(
            "app_error",
            extra={
                "request_id": request_id,
                "code": exc.code,
                "status": exc.status_code,
                "message": exc.message,
                "internal_detail": exc.internal_detail,
            },
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "code": exc.code,
                "message": exc.message,
                "detail": exc.detail,
                "request_id": request_id,
            },
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        message = _format_validation_error(exc)
        logger.info(
            "validation_error",
            extra={
                "request_id": request_id,
                "path": request.url.path,
                "error_count": len(exc.errors()),
            },
        )
        return JSONResponse(
            status_code=422,
            content={
                "success": False,
                "code": "validation_error",
                "message": message,
                "detail": jsonable_encoder(exc.errors()),
                "request_id": request_id,
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        code, default_msg = _HTTP_STATUS_CODES.get(
            exc.status_code, (f"http_{exc.status_code}", "请求处理失败")
        )

        if isinstance(exc.detail, str) and exc.detail.strip():
            message = exc.detail.strip()
            detail: object | None = None
        elif isinstance(exc.detail, dict):
            message = str(exc.detail.get("message") or default_msg)
            detail = exc.detail
        else:
            message = default_msg
            detail = exc.detail

        return JSONResponse(
            status_code=exc.status_code,
            headers=exc.headers,
            content={
                "success": False,
                "code": code,
                "message": message,
                "detail": detail,
                "request_id": request_id,
            },
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        logger.exception(
            "unhandled_error",
            extra={"request_id": request_id, "path": request.url.path},
        )
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "code": "internal_error",
                # 不把内部异常细节泄露给客户端
                "message": "服务器内部错误，请稍后重试",
                "detail": None,
                "request_id": request_id,
            },
        )
