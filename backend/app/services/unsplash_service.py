"""Unsplash 图片服务（异步）。

改进点：
- 同步 ``requests`` 改为 ``httpx.AsyncClient``，不再阻塞事件循环。
- 认证从 query string 的 ``client_id`` 改为 ``Authorization: Client-ID`` 头，
  避免密钥进入访问日志与 Referer。
- 失败返回空列表并记录日志，不抛异常（图片属于可降级能力）。
"""

from __future__ import annotations

import httpx

from ..config import get_settings
from ..core.logging import get_logger

logger = get_logger(__name__)


class UnsplashClient:
    """Unsplash 图片异步客户端。"""

    def __init__(
        self,
        access_key: str | None = None,
        base_url: str | None = None,
        timeout: float | None = None,
    ) -> None:
        settings = get_settings()
        self._access_key = (
            access_key if access_key is not None else settings.unsplash_access_key
        )
        self._base_url = (base_url or settings.unsplash_base_url).rstrip("/")
        self._timeout = timeout if timeout is not None else settings.unsplash_timeout
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> UnsplashClient:
        await self.start()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.close()

    async def start(self) -> None:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                timeout=httpx.Timeout(self._timeout),
                headers={
                    "Accept-Version": "v1",
                    "User-Agent": "trip-planner/2.0",
                },
            )

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    @property
    def enabled(self) -> bool:
        return bool(self._access_key)

    async def search_photos(self, query: str, per_page: int = 5) -> list[dict]:
        """搜索图片，返回精简后的结果。"""
        if not self.enabled:
            return []
        if self._client is None:
            await self.start()
        assert self._client is not None

        try:
            response = await self._client.get(
                "/search/photos",
                params={"query": query, "per_page": per_page, "orientation": "landscape"},
                headers={"Authorization": f"Client-ID {self._access_key}"},
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPError as exc:
            logger.warning(
                "unsplash_search_failed", extra={"query": query, "error": str(exc)}
            )
            return []

        photos: list[dict] = []
        for item in payload.get("results") or []:
            urls = item.get("urls") or {}
            photos.append(
                {
                    "id": item.get("id"),
                    "url": urls.get("regular"),
                    "thumb": urls.get("thumb"),
                    "description": item.get("description")
                    or item.get("alt_description"),
                    "photographer": (item.get("user") or {}).get("name"),
                }
            )
        return photos

    async def get_photo_url(self, query: str) -> str | None:
        """获取单张图片 URL。"""
        photos = await self.search_photos(query, per_page=1)
        return photos[0].get("url") if photos else None


_client: UnsplashClient | None = None


def get_unsplash_client() -> UnsplashClient:
    """获取全局 Unsplash 客户端（惰性创建）。"""
    global _client
    if _client is None:
        _client = UnsplashClient()
    return _client


async def close_unsplash_client() -> None:
    """关闭全局客户端。"""
    global _client
    if _client is not None:
        await _client.close()
        _client = None
