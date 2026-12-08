"""应用配置管理。

使用 pydantic-settings 从环境变量 / .env 文件加载配置。

关键设计：显式指定 .env 路径为 backend/.env，避免 python-dotenv 的
find_dotenv() 依赖调用栈向上搜索导致"从仓库根目录启动时配置静默丢失"。
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/ 目录（本文件位于 backend/app/config.py）
BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    """应用配置。"""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---- 应用 ----
    app_name: str = "智能旅行助手"
    app_version: str = "2.0.0"
    debug: bool = False
    log_level: str = "INFO"
    log_json: bool = False

    # ---- 服务器 ----
    host: str = "127.0.0.1"
    port: int = 8000

    # ---- CORS ----
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # ---- LLM ----
    llm_api_key: str = Field(default="", alias="LLM_API_KEY")
    llm_base_url: str = Field(default="https://api.deepseek.com", alias="LLM_BASE_URL")
    llm_model_id: str = Field(default="deepseek-chat", alias="LLM_MODEL_ID")
    llm_timeout: int = Field(default=90, alias="LLM_TIMEOUT")
    llm_max_retries: int = Field(default=2, alias="LLM_MAX_RETRIES")
    llm_temperature: float = Field(default=0.3, alias="LLM_TEMPERATURE")

    # ---- 高德地图（REST API）----
    amap_api_key: str = Field(default="", alias="AMAP_API_KEY")
    amap_base_url: str = "https://restapi.amap.com"
    amap_timeout: int = 15
    amap_max_retries: int = 2
    # 个人开发者 key 约 3 QPS，默认把请求间隔压到 0.35 秒（约 2.8 QPS）
    amap_min_interval: float = 0.35
    amap_max_concurrency: int = 2

    # ---- Unsplash ----
    unsplash_access_key: str = Field(default="", alias="UNSPLASH_ACCESS_KEY")
    unsplash_base_url: str = "https://api.unsplash.com"
    unsplash_timeout: int = 10

    # ---- 限流 ----
    rate_limit_per_minute: int = Field(default=10, alias="RATE_LIMIT_PER_MINUTE")

    @field_validator("llm_api_key", "amap_api_key", "unsplash_access_key", mode="before")
    @classmethod
    def _strip_quotes(cls, v: object) -> object:
        if isinstance(v, str):
            return v.strip().strip('"').strip("'")
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def require(self, *names: Literal["llm_api_key", "amap_api_key"]) -> None:
        """校验必需配置，缺失时抛出明确的错误。"""
        missing = [n for n in names if not getattr(self, n)]
        if missing:
            env_names = {
                "llm_api_key": "LLM_API_KEY",
                "amap_api_key": "AMAP_API_KEY",
            }
            detail = "、".join(env_names[n] for n in missing)
            raise RuntimeError(
                f"缺少必需配置：{detail}。请在 {ENV_FILE} 中设置。"
            )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """返回全局唯一的配置实例。"""
    return Settings()


def reset_settings_cache() -> None:
    """清空配置缓存（测试用）。"""
    get_settings.cache_clear()
