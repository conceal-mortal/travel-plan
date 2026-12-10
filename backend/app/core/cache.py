"""轻量异步 LRU + TTL 缓存与并发请求合并（Singleflight）。"""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from typing import Generic, Hashable, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")
_MISSING = object()


class AsyncTTLCache(Generic[K, V]):
    """有界内存 LRU+TTL 缓存，支持并发同 key 请求合并为单次上游调用。"""

    def __init__(self, *, maxsize: int = 256, ttl: float = 1800.0) -> None:
        self._maxsize = max(1, maxsize)
        self._ttl = ttl
        self._store: OrderedDict[K, tuple[float, V]] = OrderedDict()
        self._inflight: dict[K, asyncio.Future[V]] = {}

    def get(self, key: K) -> V | object:
        entry = self._store.get(key)
        if entry is None:
            return _MISSING
        expires_at, value = entry
        if self._ttl > 0 and time.monotonic() >= expires_at:
            self._store.pop(key, None)
            return _MISSING
        self._store.move_to_end(key)
        return value

    def set(self, key: K, value: V) -> None:
        expires_at = time.monotonic() + self._ttl if self._ttl > 0 else float("inf")
        self._store[key] = (expires_at, value)
        self._store.move_to_end(key)
        while len(self._store) > self._maxsize:
            self._store.popitem(last=False)

    def clear(self) -> None:
        self._store.clear()

    async def get_or_load(self, key: K, loader: Callable[[], Awaitable[V]]) -> V:
        cached = self.get(key)
        if cached is not _MISSING:
            return cached  # type: ignore[return-value]

        existing = self._inflight.get(key)
        if existing is not None:
            return await asyncio.shield(existing)

        loop = asyncio.get_running_loop()
        fut: asyncio.Future[V] = loop.create_future()
        self._inflight[key] = fut
        try:
            value = await loader()
            self.set(key, value)
            if not fut.done():
                fut.set_result(value)
            return value
        except BaseException as exc:
            if not fut.done():
                fut.set_exception(exc)
                # 标记异常已被读取，避免无并发等待者时 asyncio GC 报 "Future exception was never retrieved"
                fut.exception()
            raise
        finally:
            self._inflight.pop(key, None)
