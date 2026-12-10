"""领域异常定义。"""

from __future__ import annotations


class AppError(Exception):
    status_code: int = 500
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
        self.detail = detail
        self.internal_detail = internal_detail


class ConfigurationError(AppError):
    status_code, code = 500, "configuration_error"


class UpstreamError(AppError):
    status_code, code = 502, "upstream_error"


class UpstreamTimeoutError(UpstreamError):
    status_code, code = 504, "upstream_timeout"


class RateLimitError(AppError):
    status_code, code = 429, "rate_limited"


class ValidationError(AppError):
    status_code, code = 422, "validation_error"


class InvalidCityError(ValidationError):
    status_code, code = 422, "invalid_city"


class NotFoundError(AppError):
    status_code, code = 404, "not_found"


class PlanGenerationError(AppError):
    status_code, code = 502, "plan_generation_failed"
