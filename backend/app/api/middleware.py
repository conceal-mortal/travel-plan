"""API 中间件：请求 ID、分组滑动窗口限流（豁免健康探针）与统一 ErrorResponse 异常处理。"""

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

_HTTP_CODES: dict[int, tuple[str, str]] = {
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
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        request.state.request_id = req_id
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        logger.info("http_request", extra={"request_id": req_id, "method": request.method, "path": request.url.path, "status": response.status_code, "elapsed_ms": round((time.perf_counter() - started) * 1000, 1)})
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: object, *, limit: int, window_seconds: float = 60.0, group_limits: dict[str, int] | None = None) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self._limit = max(0, int(limit))
        self._window = window_seconds
        self._group_limits = {k: max(0, int(v)) for k, v in (group_limits or {}).items()}
        self._hits: dict[tuple[str, str], deque[float]] = {}
        self._lock = asyncio.Lock()

    @staticmethod
    def _is_exempt(path: str) -> bool:
        return not path.startswith("/api/") or path.rstrip("/").endswith("/health")

    @staticmethod
    def _resolve_group(path: str) -> str:
        if path.startswith("/api/trip/plan"):
            return "trip_plan"
        if path.startswith("/api/map/"):
            return "map"
        if path.startswith("/api/poi/"):
            return "poi"
        return "default"

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        path = request.url.path
        if self._is_exempt(path):
            return await call_next(request)
        group = self._resolve_group(path)
        limit = self._group_limits.get(group, self._limit)
        if limit <= 0:
            return await call_next(request)

        bucket_key = (request.client.host if request.client else "unknown", group)
        now = time.monotonic()
        async with self._lock:
            bucket = self._hits.setdefault(bucket_key, deque())
            cutoff = now - self._window
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(bucket[0] + self._window - now) + 1)
                return JSONResponse(
                    status_code=429,
                    headers={"Retry-After": str(retry_after)},
                    content={
                        "success": False,
                        "code": "rate_limited",
                        "message": f"请求过于频繁，每分钟最多 {limit} 次，请 {retry_after} 秒后重试",
                        "detail": None,
                        "request_id": getattr(request.state, "request_id", None),
                    },
                )
            bucket.append(now)
            if len(self._hits) > 1024:
                for k in [k for k, v in self._hits.items() if not v]:
                    del self._hits[k]

        response = await call_next(request)
        if group == "trip_plan" and response.status_code == 422:
            async with self._lock:
                if (b := self._hits.get(bucket_key)):
                    try:
                        b.remove(now)
                    except ValueError:
                        pass
        return response


def _format_validation_error(exc: RequestValidationError) -> str:
    errors = exc.errors()
    if not errors:
        return "请求参数校验失败"
    first = errors[0]
    msg = str(first.get("msg") or "参数不合法").strip().removeprefix("Value error, ").strip()
    loc = [str(p) for p in (first.get("loc") or ()) if p not in ("body", "query", "path")]
    if loc and msg.lower() in {"field required", "missing"}:
        return f"缺少必填参数：{'.'.join(loc)}"
    return f"参数 {'.'.join(loc)} 校验失败：{msg}" if (loc and not any(p in msg for p in loc)) else msg


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        req_id = getattr(request.state, "request_id", None)
        logger.warning("app_error", extra={"request_id": req_id, "code": exc.code, "status": exc.status_code, "internal_detail": exc.internal_detail})
        return JSONResponse(status_code=exc.status_code, content={"success": False, "code": exc.code, "message": exc.message, "detail": exc.detail, "request_id": req_id})

    @app.exception_handler(RequestValidationError)
    async def _handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        req_id = getattr(request.state, "request_id", None)
        return JSONResponse(status_code=422, content={"success": False, "code": "validation_error", "message": _format_validation_error(exc), "detail": jsonable_encoder(exc.errors()), "request_id": req_id})

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        req_id = getattr(request.state, "request_id", None)
        code, default_msg = _HTTP_CODES.get(exc.status_code, (f"http_{exc.status_code}", "请求处理失败"))
        if isinstance(exc.detail, str) and exc.detail.strip():
            msg, detail = exc.detail.strip(), None
        elif isinstance(exc.detail, dict):
            msg, detail = str(exc.detail.get("message") or default_msg), exc.detail
        else:
            msg, detail = default_msg, exc.detail
        return JSONResponse(status_code=exc.status_code, headers=exc.headers, content={"success": False, "code": code, "message": msg, "detail": detail, "request_id": req_id})

    @app.exception_handler(Exception)
    async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        req_id = getattr(request.state, "request_id", None)
        logger.exception("unhandled_error", extra={"request_id": req_id, "path": request.url.path})
        return JSONResponse(status_code=500, content={"success": False, "code": "internal_error", "message": "服务器内部错误，请稍后重试", "detail": None, "request_id": req_id})
