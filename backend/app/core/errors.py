"""领域异常定义。

统一异常层次让 API 层能够把内部错误映射为语义正确的 HTTP 状态码，
而不是把所有失败都包装成 200 + success=True。
"""

from __future__ import annotations


class AppError(Exception):
    """所有业务异常的基类。"""

    #: 默认 HTTP 状态码
    status_code: int = 500
    #: 机器可读的错误码
    code: str = "internal_error"

    def __init__(
        self,
        message: str,
        *,
        detail: object | None = None,
        internal_detail: object | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        #: 允许返回给调用方的安全详情
        self.detail = detail
        #: 仅用于服务端日志排障的内部上下文，绝不透传给外部响应
        self.internal_detail = internal_detail


class ConfigurationError(AppError):
    """配置缺失或非法。"""

    status_code = 500
    code = "configuration_error"


class UpstreamError(AppError):
    """上游依赖（高德、LLM、Unsplash）返回错误或不可达。"""

    status_code = 502
    code = "upstream_error"


class UpstreamTimeoutError(UpstreamError):
    """上游依赖超时。"""

    status_code = 504
    code = "upstream_timeout"


class RateLimitError(AppError):
    """触发限流。

    既用于「上游（高德）限流」这类业务错误，也用于本服务自身对客户端
    的限流（:class:`app.api.middleware.RateLimitMiddleware`）。
    """

    status_code = 429
    code = "rate_limited"


class ValidationError(AppError):
    """业务校验失败。"""

    status_code = 422
    code = "validation_error"


class InvalidCityError(ValidationError):
    """无法识别或不支持的城市名称。"""

    status_code = 422
    code = "invalid_city"


class NotFoundError(AppError):
    """请求的资源不存在。"""

    status_code = 404
    code = "not_found"


class PlanGenerationError(AppError):
    """行程生成失败（LLM 输出无法解析、校验不通过等）。"""

    status_code = 502
    code = "plan_generation_failed"
