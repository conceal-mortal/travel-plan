"""LLM 服务层（基于 langchain-openai）。

用 ``ChatOpenAI`` 统一对接任何 OpenAI 兼容端点（DeepSeek / OpenAI / 通义 等）。
结构化输出统一使用 ``function_calling`` 方式，因为 DeepSeek 目前不支持
``json_schema`` 形式的 response_format（实测返回
``This response_format type is unavailable now``）。
"""

from __future__ import annotations

from functools import lru_cache
from typing import TypeVar

from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from ..config import get_settings
from ..core.errors import ConfigurationError
from ..core.logging import get_logger

logger = get_logger(__name__)

T = TypeVar("T", bound=BaseModel)


def build_chat_model(
    *,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> ChatOpenAI:
    """构造 ChatOpenAI 实例。

    DeepSeek 等 OpenAI 兼容端点通过 ``base_url`` 指定。
    """
    settings = get_settings()
    if not settings.llm_api_key:
        raise ConfigurationError(
            "缺少 LLM_API_KEY，无法调用大模型",
            detail={"hint": f"请在 {settings.__class__.__module__} 对应的 .env 中配置"},
        )

    kwargs: dict[str, object] = {
        "model": settings.llm_model_id,
        "api_key": settings.llm_api_key,
        "base_url": settings.llm_base_url,
        "temperature": (
            temperature if temperature is not None else settings.llm_temperature
        ),
        "timeout": settings.llm_timeout,
        "max_retries": settings.llm_max_retries,
    }
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens

    return ChatOpenAI(**kwargs)


@lru_cache(maxsize=4)
def get_chat_model() -> ChatOpenAI:
    """获取默认 LLM 实例（带缓存）。"""
    model = build_chat_model()
    logger.info(
        "llm_initialized",
        extra={"model": model.model_name, "base_url": str(model.openai_api_base)},
    )
    return model


def get_structured_model(
    schema: type[T], *, temperature: float | None = None
) -> BaseChatModel:
    """返回绑定到指定 Pydantic schema 的结构化输出模型。

    使用 ``function_calling`` 方式，兼容 DeepSeek。
    """
    model = build_chat_model(temperature=temperature)
    return model.with_structured_output(schema, method="function_calling")


def reset_llm_cache() -> None:
    """清空 LLM 缓存（测试用）。"""
    get_chat_model.cache_clear()
