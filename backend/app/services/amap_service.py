"""高德地图 Web 服务 REST API 异步客户端（多级 LRU+TTL 缓存、Singleflight、连接池复用）。"""

from __future__ import annotations

import asyncio
import random
import re
from typing import Any

import httpx

from ..config import get_settings
from ..core.cache import AsyncTTLCache
from ..core.errors import InvalidCityError, UpstreamError, UpstreamTimeoutError, ValidationError
from ..core.logging import get_logger
from ..models.schemas import DayRouteInfo, Location, POIInfo, RouteInfo, RouteSegment, WeatherInfo

logger = get_logger(__name__)

POI_TYPE_SCENIC = "110000"
POI_TYPE_HOTEL = "100000"
_INVALID_CITY_RE = re.compile(r"[\x00-\x1f<>/{}\[\]\\|;`$]")
_UNROUTABLE_CODES = frozenset({"20800", "20801", "20802", "20803", "20003", "10045"})
_UNROUTABLE_INFOS = frozenset({
    "NO_ROADS_NEARBY", "ROUTE_FAIL", "OVER_DIRECTION_RANGE",
    "OUT_OF_SERVICE", "USER_ABROAD_DAILY_QUERY_OVER_LIMIT",
})
_ROUTE_PATHS = {
    "driving": "/v3/direction/driving",
    "walking": "/v3/direction/walking",
    "bicycling": "/v4/direction/bicycling",
}
_ROUTE_LABELS = {"driving": "驾车", "walking": "步行", "bicycling": "骑行"}


def _friendly_amap_message(info: str, infocode: str) -> str:
    code, upper = (infocode or "").strip(), (info or "").strip().upper()
    if code in {"10001", "10002", "10008", "10009", "10010"} or "INVALID_USER_KEY" in upper:
        return "地图服务鉴权配置异常，请联系管理员检查配置"
    if code in {"10003", "10004", "10019", "10020", "10021", "10044", "10045"} or "OVER_LIMIT" in upper:
        return "地图服务调用配额受限，请稍后重试"
    if code in {"20000", "20001", "20002"}:
        return "地图查询参数不合法，请检查输入后重试"
    return "地图服务暂时不可用，请稍后重试"


def _to_str(value: Any) -> str:
    return "" if value is None or isinstance(value, (list, tuple)) else str(value).strip()


def _parse_location(raw: Any) -> Location | None:
    text = _to_str(raw)
    if "," not in text:
        return None
    try:
        lng_s, lat_s = text.split(",", 1)
        return Location(longitude=float(lng_s), latitude=float(lat_s))
    except (TypeError, ValueError):
        return None


def _parse_float(raw: Any, default: float = 0.0) -> float:
    text = _to_str(raw)
    try:
        return float(text) if text else default
    except ValueError:
        return default


def _parse_int(raw: Any, default: int = 0) -> int:
    text = _to_str(raw)
    try:
        return int(float(text)) if text else default
    except ValueError:
        return default


def _parse_poi(raw: dict[str, Any]) -> POIInfo | None:
    loc = _parse_location(raw.get("location"))
    if loc is None:
        return None
    ext = raw.get("biz_ext") or {}
    return POIInfo(
        id=_to_str(raw.get("id")),
        name=_to_str(raw.get("name")),
        type=_to_str(raw.get("type")),
        address=_to_str(raw.get("address")),
        location=loc,
        tel=_to_str(raw.get("tel")) or None,
        rating=_parse_float(ext.get("rating")) or None,
        cost=_parse_float(ext.get("cost")) or None,
        photos=[_to_str(p.get("url")) for p in (raw.get("photos") or []) if isinstance(p, dict) and p.get("url")],
    )


def _parse_polyline(raw: Any) -> list[tuple[float, float]]:
    text = _to_str(raw)
    if not text:
        return []
    points: list[tuple[float, float]] = []
    for pair in text.split(";"):
        if "," not in pair:
            continue
        try:
            lng, lat = (float(x) for x in pair.split(",", 1))
        except ValueError:
            continue
        if -180 <= lng <= 180 and -90 <= lat <= 90:
            points.append((lng, lat))
    return points


def _join_polylines(polylines: list[list[tuple[float, float]]]) -> list[tuple[float, float]]:
    merged: list[tuple[float, float]] = []
    for pts in polylines:
        if pts:
            merged.extend(pts[1:] if merged and merged[-1] == pts[0] else pts)
    return merged


class AmapClient:
    _RETRYABLE_CODES = frozenset({
        "CUQPS_HAS_EXCEEDED_THE_LIMIT", "CUQPS_HAS_EXCEEDED_THE_LIMIT_2", "CKQPS_HAS_EXCEEDED_THE_LIMIT"
    })

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        max_concurrency: int = 2,
        min_interval: float | None = None,
        retry_backoff: float = 0.6,
    ) -> None:
        s = get_settings()
        self._api_key = api_key if api_key is not None else s.amap_api_key
        self._base_url = (base_url or s.amap_base_url).rstrip("/")
        self._timeout = timeout if timeout is not None else s.amap_timeout
        self._max_retries = max_retries if max_retries is not None else s.amap_max_retries
        self._max_rate_retries = 4
        self._retry_backoff = max(0.0, retry_backoff)
        self._client: httpx.AsyncClient | None = None
        self._semaphore = asyncio.Semaphore(max(1, max_concurrency or s.amap_max_concurrency))
        self._min_interval = min_interval if min_interval is not None else s.amap_min_interval
        self._next_slot = 0.0
        self._slot_lock = asyncio.Lock()

        # 多级有界 LRU+TTL 缓存（内置并发请求合并）
        self._city_cache: AsyncTTLCache[str, tuple[str, str, Location | None]] = AsyncTTLCache(maxsize=256, ttl=86400.0)
        self._poi_cache: AsyncTTLCache[tuple, list[POIInfo]] = AsyncTTLCache(maxsize=256, ttl=1800.0)
        self._detail_cache: AsyncTTLCache[str, POIInfo | None] = AsyncTTLCache(maxsize=256, ttl=3600.0)
        self._weather_cache: AsyncTTLCache[tuple[str, int], list[WeatherInfo]] = AsyncTTLCache(maxsize=128, ttl=1800.0)
        self._route_cache: AsyncTTLCache[tuple[str, str, str], RouteInfo | None] = AsyncTTLCache(maxsize=512, ttl=3600.0)

    async def __aenter__(self) -> AmapClient:
        await self.start()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.close()

    async def start(self) -> None:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                timeout=httpx.Timeout(self._timeout),
                limits=httpx.Limits(max_keepalive_connections=10, max_connections=16),
                headers={"User-Agent": "trip-planner/2.0"},
            )

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _throttle(self) -> None:
        if self._min_interval <= 0:
            return
        loop = asyncio.get_running_loop()
        async with self._slot_lock:
            now = loop.time()
            if (wait := self._next_slot - now) > 0:
                await asyncio.sleep(wait)
                now = loop.time()
            self._next_slot = now + self._min_interval

    async def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        if not self._api_key:
            raise UpstreamError("地图服务未完成密钥配置，请联系管理员", internal_detail={"missing": "AMAP_API_KEY", "path": path})
        if self._client is None:
            await self.start()
        assert self._client is not None

        query = {k: v for k, v in params.items() if v is not None and v != ""}
        query["key"] = self._api_key

        last_error: Exception | None = None
        rate_attempt = attempt = 0
        while attempt <= self._max_retries:
            try:
                await self._throttle()
                async with self._semaphore:
                    resp = await self._client.get(path, params=query)
                resp.raise_for_status()
                payload: dict[str, Any] = resp.json()
            except httpx.TimeoutException as exc:
                last_error = exc
                logger.warning("amap_timeout", extra={"path": path, "attempt": attempt + 1})
            except httpx.HTTPError as exc:
                last_error = exc
                logger.warning("amap_http_error", extra={"path": path, "attempt": attempt + 1, "error": str(exc)})
            else:
                status = _to_str(payload.get("status"))
                if status:
                    if status == "1":
                        return payload
                    info, infocode = _to_str(payload.get("info")), _to_str(payload.get("infocode"))
                else:
                    errcode = payload.get("errcode")
                    if errcode is not None and _to_str(errcode) == "0":
                        return payload
                    info, infocode = _to_str(payload.get("errmsg")), _to_str(errcode)

                if infocode in self._RETRYABLE_CODES and rate_attempt < self._max_rate_retries:
                    rate_attempt += 1
                    logger.warning("amap_rate_limited", extra={"path": path, "rate_attempt": rate_attempt, "infocode": infocode})
                    if self._retry_backoff > 0:
                        await asyncio.sleep(self._retry_backoff * (2 ** (rate_attempt - 1)) + random.uniform(0, 0.3))
                    continue

                logger.error("amap_api_error", extra={"path": path, "info": info, "infocode": infocode})
                raise UpstreamError(
                    _friendly_amap_message(info, infocode),
                    internal_detail={"path": path, "info": info, "infocode": infocode},
                )

            if attempt < self._max_retries and self._retry_backoff > 0:
                await asyncio.sleep((self._retry_backoff * 0.67) * (2**attempt))
            attempt += 1

        if isinstance(last_error, httpx.TimeoutException):
            raise UpstreamTimeoutError("地图服务请求超时，请稍后重试", internal_detail={"path": path}) from last_error
        raise UpstreamError("地图服务暂时不可达，请稍后重试", internal_detail={"path": path, "error": str(last_error)}) from last_error

    async def resolve_city(self, city: str) -> tuple[str, str, Location | None]:
        key = (city or "").strip()
        if not key or _INVALID_CITY_RE.search(key) or key.isdigit():
            raise InvalidCityError(f"无法识别城市「{city}」，请输入有效的中国城市名称", detail={"city": city})

        async def _load() -> tuple[str, str, Location | None]:
            payload = await self._get("/v3/config/district", {"keywords": key, "subdistrict": 0, "extensions": "base"})
            districts = payload.get("districts") or []
            if not districts:
                raise InvalidCityError(f"无法解析城市「{key}」，请输入有效的中国城市名称", detail={"city": key})
            d = districts[0]
            return _to_str(d.get("adcode")), _to_str(d.get("citycode")), _parse_location(d.get("center"))

        return await self._city_cache.get_or_load(key, _load)

    async def search_poi(
        self,
        keywords: str,
        city: str,
        *,
        types: str | None = None,
        citylimit: bool = True,
        page: int = 1,
        page_size: int = 10,
    ) -> list[POIInfo]:
        offset = min(max(page_size, 1), 25)
        pg = max(page, 1)
        cache_key = (keywords.strip(), city.strip(), types or "", citylimit, pg, offset)

        async def _load() -> list[POIInfo]:
            payload = await self._get(
                "/v3/place/text",
                {
                    "keywords": keywords,
                    "city": city,
                    "types": types,
                    "citylimit": "true" if citylimit else "false",
                    "offset": offset,
                    "page": pg,
                    "extensions": "all",
                },
            )
            return [p for raw in (payload.get("pois") or []) if (p := _parse_poi(raw)) is not None]

        return await self._poi_cache.get_or_load(cache_key, _load)

    async def search_attractions(self, city: str, keywords: str, *, limit: int = 8) -> list[POIInfo]:
        pois = await self.search_poi(keywords=keywords or "景点", city=city, types=None, page_size=max(limit * 2, 10))
        return [p for p in pois if p.is_attraction_like][:limit]

    async def search_hotels(self, city: str, *, keywords: str = "酒店", limit: int = 8) -> list[POIInfo]:
        return await self.search_poi(keywords=keywords, city=city, types=POI_TYPE_HOTEL, page_size=limit)

    async def get_poi_detail(self, poi_id: str) -> POIInfo | None:
        async def _load() -> POIInfo | None:
            payload = await self._get("/v3/place/detail", {"id": poi_id, "extensions": "all"})
            pois = payload.get("pois") or []
            return _parse_poi(pois[0]) if pois else None

        return await self._detail_cache.get_or_load(poi_id.strip(), _load)

    async def get_weather(self, city: str, *, days: int = 4) -> list[WeatherInfo]:
        adcode, _, _ = await self.resolve_city(city)

        async def _load() -> list[WeatherInfo]:
            payload = await self._get("/v3/weather/weatherInfo", {"city": adcode, "extensions": "all"})
            forecasts = payload.get("forecasts") or []
            casts = (forecasts[0].get("casts") or []) if forecasts else []
            return [
                WeatherInfo(
                    date=_to_str(c.get("date")),
                    day_weather=_to_str(c.get("dayweather")),
                    night_weather=_to_str(c.get("nightweather")),
                    day_temp=_parse_int(c.get("daytemp")),
                    night_temp=_parse_int(c.get("nighttemp")),
                    wind_direction=_to_str(c.get("daywind")),
                    wind_power=_to_str(c.get("daypower")),
                )
                for c in casts[:days]
            ]

        return await self._weather_cache.get_or_load((adcode, days), _load)

    @staticmethod
    def _is_unroutable(exc: UpstreamError) -> bool:
        d = exc.internal_detail if isinstance(exc.internal_detail, dict) else {}
        return str(d.get("infocode") or "").strip() in _UNROUTABLE_CODES or str(d.get("info") or "").strip().upper() in _UNROUTABLE_INFOS

    async def plan_route(
        self, origin: Location, destination: Location, *, route_type: str = "driving"
    ) -> RouteInfo | None:
        cache_key = (
            f"{origin.longitude:.5f},{origin.latitude:.5f}",
            f"{destination.longitude:.5f},{destination.latitude:.5f}",
            route_type,
        )

        async def _load() -> RouteInfo | None:
            origin_str = f"{origin.longitude},{origin.latitude}"
            dest_str = f"{destination.longitude},{destination.latitude}"
            path = _ROUTE_PATHS.get(route_type, "/v3/direction/driving")
            try:
                payload = await self._get(path, {"origin": origin_str, "destination": dest_str, "extensions": "all"})
            except UpstreamError as exc:
                if self._is_unroutable(exc):
                    logger.info("amap_route_unroutable", extra={"route_type": route_type, "internal_detail": exc.internal_detail})
                    return None
                raise

            paths = ((payload.get("data") if route_type == "bicycling" else payload.get("route")) or {}).get("paths") or []
            if not paths:
                return None
            best = paths[0]
            distance, duration = _parse_float(best.get("distance")), _parse_int(best.get("duration"))
            polyline = _join_polylines([_parse_polyline(s.get("polyline")) for s in (best.get("steps") or []) if isinstance(s, dict)])
            label = _ROUTE_LABELS.get(route_type, route_type)
            return RouteInfo(
                distance=distance,
                duration=duration,
                route_type=route_type,
                description=f"{label}约 {distance / 1000:.1f} 公里，预计 {duration // 60} 分钟",
                polyline=polyline,
            )

        return await self._route_cache.get_or_load(cache_key, _load)

    async def plan_day_route(
        self, waypoints: list[Location], *, route_type: str = "walking"
    ) -> DayRouteInfo | None:
        if len(waypoints) < 2:
            raise ValidationError("至少需要 2 个坐标点才能规划路线", detail={"waypoints": len(waypoints)})

        segments: list[RouteSegment] = []
        polylines: list[list[tuple[float, float]]] = []
        total_distance = 0.0
        total_duration = failed = upstream_failures = 0

        for idx in range(len(waypoints) - 1):
            try:
                route = await self.plan_route(waypoints[idx], waypoints[idx + 1], route_type=route_type)
            except UpstreamError as exc:
                failed += 1
                upstream_failures += 1
                logger.warning("day_route_segment_failed", extra={"segment": idx, "route_type": route_type, "error": exc.message})
                continue
            if route is None:
                failed += 1
                logger.warning("day_route_segment_empty", extra={"segment": idx, "route_type": route_type})
                continue
            segments.append(RouteSegment(distance=route.distance, duration=route.duration, polyline=route.polyline))
            polylines.append(route.polyline)
            total_distance += route.distance
            total_duration += route.duration

        if not segments:
            if upstream_failures > 0:
                raise UpstreamError(
                    "所有分段的路线规划均因上游服务异常失败，请稍后重试",
                    internal_detail={"segments": len(waypoints) - 1, "route_type": route_type},
                )
            return None

        label = _ROUTE_LABELS.get(route_type, route_type)
        degraded = failed > 0
        return DayRouteInfo(
            route_type=route_type,
            distance=total_distance,
            duration=total_duration,
            polyline=_join_polylines(polylines),
            segments=segments,
            degraded=degraded,
            description=(
                f"{label}约 {total_distance / 1000:.1f} 公里，预计 {total_duration // 60} 分钟"
                + (f"（{failed} 段未能规划，已跳过）" if degraded else "")
            ),
        )


_client: AmapClient | None = None


def get_amap_client() -> AmapClient:
    global _client
    if _client is None:
        _client = AmapClient()
    return _client


async def close_amap_client() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None
