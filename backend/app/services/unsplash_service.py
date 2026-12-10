"""Unsplash 图片异步客户端（内置 TTL 缓存与并发合并）。"""

from __future__ import annotations

import httpx

from ..config import get_settings
from ..core.cache import AsyncTTLCache
from ..core.logging import get_logger

logger = get_logger(__name__)


class UnsplashClient:
    def __init__(
        self, access_key: str | None = None, base_url: str | None = None, timeout: float | None = None
    ) -> None:
        s = get_settings()
        self._access_key = access_key if access_key is not None else s.unsplash_access_key
        self._base_url = (base_url or s.unsplash_base_url).rstrip("/")
        self._timeout = timeout if timeout is not None else s.unsplash_timeout
        self._client: httpx.AsyncClient | None = None
        self._cache: AsyncTTLCache[tuple[str, int], list[dict]] = AsyncTTLCache(maxsize=256, ttl=7200.0)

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
                headers={"Accept-Version": "v1", "User-Agent": "trip-planner/2.0"},
            )

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    @property
    def enabled(self) -> bool:
        return bool(self._access_key)

    async def search_photos(self, query: str, per_page: int = 5) -> list[dict]:
        if not self.enabled:
            return []

        async def _fetch() -> list[dict]:
            if self._client is None:
                await self.start()
            assert self._client is not None
            try:
                resp = await self._client.get(
                    "/search/photos",
                    params={"query": query, "per_page": per_page, "orientation": "landscape"},
                    headers={"Authorization": f"Client-ID {self._access_key}"},
                )
                resp.raise_for_status()
                payload = resp.json()
            except httpx.HTTPError as exc:
                logger.warning("unsplash_search_failed", extra={"query": query, "error": str(exc)})
                return []
            return [
                {
                    "id": item.get("id"),
                    "url": (item.get("urls") or {}).get("regular"),
                    "thumb": (item.get("urls") or {}).get("thumb"),
                    "description": item.get("description") or item.get("alt_description"),
                    "photographer": (item.get("user") or {}).get("name"),
                }
                for item in (payload.get("results") or [])
            ]

        return await self._cache.get_or_load((query.strip(), per_page), _fetch)

    async def get_photo_url(self, query: str) -> str | None:
        photos = await self.search_photos(query, per_page=1)
        return photos[0].get("url") if photos else None


_client: UnsplashClient | None = None


def get_unsplash_client() -> UnsplashClient:
    global _client
    if _client is None:
        _client = UnsplashClient()
    return _client


async def close_unsplash_client() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None
