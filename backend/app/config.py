"""应用配置管理（显式定位 backend/.env）。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE), env_file_encoding="utf-8", case_sensitive=False, extra="ignore"
    )

    app_name: str = "智能旅行助手"
    app_version: str = "2.0.0"
    debug: bool = False
    log_level: str = "INFO"
    log_json: bool = False
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    llm_api_key: str = Field(default="", alias="LLM_API_KEY")
    llm_base_url: str = Field(default="https://api.deepseek.com", alias="LLM_BASE_URL")
    llm_model_id: str = Field(default="deepseek-chat", alias="LLM_MODEL_ID")
    llm_timeout: int = Field(default=90, alias="LLM_TIMEOUT")
    llm_max_retries: int = Field(default=2, alias="LLM_MAX_RETRIES")
    llm_temperature: float = Field(default=0.3, alias="LLM_TEMPERATURE")

    amap_api_key: str = Field(default="", alias="AMAP_API_KEY")
    amap_base_url: str = "https://restapi.amap.com"
    amap_timeout: int = 15
    amap_max_retries: int = 2
    amap_min_interval: float = 0.35
    amap_max_concurrency: int = 2

    unsplash_access_key: str = Field(default="", alias="UNSPLASH_ACCESS_KEY")
    unsplash_base_url: str = "https://api.unsplash.com"
    unsplash_timeout: int = 10

    rate_limit_per_minute: int = Field(default=10, alias="RATE_LIMIT_PER_MINUTE")

    @field_validator("llm_api_key", "amap_api_key", "unsplash_access_key", mode="before")
    @classmethod
    def _strip_quotes(cls, v: object) -> object:
        return v.strip().strip('"').strip("'") if isinstance(v, str) else v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def require(self, *names: Literal["llm_api_key", "amap_api_key"]) -> None:
        env_names = {"llm_api_key": "LLM_API_KEY", "amap_api_key": "AMAP_API_KEY"}
        missing = [env_names[n] for n in names if not getattr(self, n)]
        if missing:
            raise RuntimeError(f"缺少必需配置：{'、'.join(missing)}。请在 {ENV_FILE} 中设置。")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
