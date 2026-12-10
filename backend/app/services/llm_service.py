"""LLM 服务层（基于 langchain-openai，缓存结构化客户端复用 HTTP 连接池）。"""

from __future__ import annotations

from functools import lru_cache
from typing import TypeVar

from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from ..config import get_settings
from ..core.errors import ConfigurationError

T = TypeVar("T", bound=BaseModel)


def build_chat_model(*, temperature: float | None = None, max_tokens: int | None = None) -> ChatOpenAI:
    s = get_settings()
    if not s.llm_api_key:
        raise ConfigurationError("缺少 LLM_API_KEY，无法调用大模型")
    kwargs: dict[str, object] = {
        "model": s.llm_model_id,
        "api_key": s.llm_api_key,
        "base_url": s.llm_base_url,
        "temperature": temperature if temperature is not None else s.llm_temperature,
        "timeout": s.llm_timeout,
        "max_retries": s.llm_max_retries,
    }
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
    return ChatOpenAI(**kwargs)


@lru_cache(maxsize=4)
def get_chat_model() -> ChatOpenAI:
    return build_chat_model()


@lru_cache(maxsize=8)
def _cached_structured_model(
    schema: type[BaseModel], temperature: float | None, api_key: str, base_url: str, model_id: str
) -> BaseChatModel:
    return build_chat_model(temperature=temperature).with_structured_output(
        schema, method="function_calling"
    )


def get_structured_model(schema: type[T], *, temperature: float | None = None) -> BaseChatModel:
    s = get_settings()
    return _cached_structured_model(schema, temperature, s.llm_api_key, s.llm_base_url, s.llm_model_id)


def reset_llm_cache() -> None:
    get_chat_model.cache_clear()
    _cached_structured_model.cache_clear()
