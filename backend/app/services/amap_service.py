"""高德地图 Web 服务 REST API 异步客户端。

设计要点
--------
1. **直连 REST API**，不依赖 MCP / uvx / amap-mcp-server 子进程。
2. **全异步**（httpx.AsyncClient），不阻塞事件循环。
3. **强类型解析**：把高德返回的字符串坐标、空数组等怪异结构统一转换成
   Pydantic 模型，调用方拿到的一定是结构化数据。
4. **语义分层与错误脱敏**：
   - 无效城市抛 :class:`InvalidCityError`（HTTP 422）；
   - 坐标无解 / 周边无道路返回 ``None`` 业务降级；
   - 上游鉴权/配额/网络故障抛 :class:`UpstreamError`（HTTP 502），
     第三方内部路径与错误码仅记服务端日志，不透传给外部响应。
"""

from __future__ import annotations

import asyncio
import random
import re
from typing import Any

import httpx

from ..config import get_settings
from ..core.errors import (
    InvalidCityError,
    UpstreamError,
    UpstreamTimeoutError,
    ValidationError,
)
from ..core.logging import get_logger
from ..models.schemas import (
    DayRouteInfo,
    Hotel,
    Location,
    POIInfo,
    RouteInfo,
    RouteSegment,
    WeatherInfo,
)

logger = get_logger(__name__)

# 高德 POI 分类码。注意景点检索**不能**用 POI_TYPE_SCENIC：keywords 与
# types 同时出现时高德会忽略关键词语义（详见 search_attractions 注释）。
POI_TYPE_SCENIC = "110000"   # 风景名胜
POI_TYPE_HOTEL = "100000"    # 住宿服务

# 明显非法的城市名字符（控制字符、路径/标签符号等）
_INVALID_CITY_PATTERN = re.compile(r"[\x00-\x1f<>/{}\[\]\\|;`$]")

# 高德路径规划中表示“坐标无解 / 周边无道路 / 超出范围”的业务返回码（非服务端故障）
_UNROUTABLE_INFOCODES: frozenset[str] = frozenset(
    {"20800", "20801", "20802", "20803", "20003", "10045"}
)
_UNROUTABLE_INFOS: frozenset[str] = frozenset(
    {
        "NO_ROADS_NEARBY",
        "ROUTE_FAIL",
        "OVER_DIRECTION_RANGE",
        "OUT_OF_SERVICE",
        "USER_ABROAD_DAILY_QUERY_OVER_LIMIT",
    }
)


def _friendly_amap_message(info: str, infocode: str) -> str:
    """将高德原始错误码/英文信息映射为不泄露内部细节的友好中文提示。"""
    code = (infocode or "").strip()
    upper = (info or "").strip().upper()

    if code in {"10001", "10002", "10008", "10009", "10010"} or "INVALID_USER_KEY" in upper:
        return "地图服务鉴权配置异常，请联系管理员检查配置"
    if code in {"10003", "10004", "10019", "10020", "10021", "10044", "10045"} or "OVER_LIMIT" in upper:
        return "地图服务调用配额受限，请稍后重试"
    if code in {"20000", "20001", "20002"}:
        return "地图查询参数不合法，请检查输入后重试"
    return "地图服务暂时不可用，请稍后重试"


def _to_str(value: Any) -> str:
    """高德把缺失的字符串字段返回成 []，统一归一化为空串。"""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ""
    return str(value).strip()


def _parse_location(raw: Any) -> Location | None:
    """解析高德的 ``"经度,纬度"`` 字符串。"""
    text = _to_str(raw)
    if not text or "," not in text:
        return None
    try:
        lng_str, lat_str = text.split(",", 1)
        return Location(longitude=float(lng_str), latitude=float(lat_str))
    except (TypeError, ValueError):
        return None


def _parse_float(raw: Any, default: float = 0.0) -> float:
    text = _to_str(raw)
    if not text:
        return default
    try:
        return float(text)
    except ValueError:
        return default


def _parse_int(raw: Any, default: int = 0) -> int:
    text = _to_str(raw)
    if not text:
        return default
    try:
        # 高德有时返回 "12.0"
        return int(float(text))
    except ValueError:
        return default


def _parse_polyline(raw: Any) -> list[tuple[float, float]]:
    """把高德 ``"lng,lat;lng,lat;..."`` 的 polyline 展开成坐标列表。"""
    text = _to_str(raw)
    if not text:
        return []

    points: list[tuple[float, float]] = []
    for pair in text.split(";"):
        pair = pair.strip()
        if not pair or "," not in pair:
            continue
        lng_str, lat_str = pair.split(",", 1)
        try:
            lng = float(lng_str)
            lat = float(lat_str)
        except ValueError:
            continue
        if -180 <= lng <= 180 and -90 <= lat <= 90:
            points.append((lng, lat))
    return points


def _join_polylines(
    polylines: list[list[tuple[float, float]]],
) -> list[tuple[float, float]]:
    """把多段路径首尾相接，去掉相邻段重复的接缝点。"""
    merged: list[tuple[float, float]] = []
    for points in polylines:
        if not points:
            continue
        if merged and merged[-1] == points[0]:
            merged.extend(points[1:])
        else:
            merged.extend(points)
    return merged


class AmapClient:
    """高德地图 REST API 异步客户端。"""

    _RETRYABLE_INFOCODES = {
        "CUQPS_HAS_EXCEEDED_THE_LIMIT",
        "CUQPS_HAS_EXCEEDED_THE_LIMIT_2",
        "CKQPS_HAS_EXCEEDED_THE_LIMIT",
    }

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        max_concurrency: int = 2,
        min_interval: float | None = None,
    ) -> None:
        settings = get_settings()
        self._api_key = api_key if api_key is not None else settings.amap_api_key
        self._base_url = (base_url or settings.amap_base_url).rstrip("/")
        self._timeout = timeout if timeout is not None else settings.amap_timeout
        self._max_retries = (
            max_retries if max_retries is not None else settings.amap_max_retries
        )
        self._max_rate_retries = 4
        self._client: httpx.AsyncClient | None = None
        self._semaphore = asyncio.Semaphore(
            max(1, max_concurrency or settings.amap_max_concurrency)
        )
        self._min_interval = (
            min_interval
            if min_interval is not None
            else settings.amap_min_interval
        )
        self._next_slot = 0.0
        self._slot_lock = asyncio.Lock()
        self._city_cache: dict[str, tuple[str, str, Location | None]] = {}
        self._route_cache: dict[tuple[str, str, str], RouteInfo] = {}

    # ------------------------------------------------------------------
    # 生命周期
    # ------------------------------------------------------------------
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
                headers={"User-Agent": "trip-planner/2.0"},
            )

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    # ------------------------------------------------------------------
    # 底层请求
    # ------------------------------------------------------------------
    async def _throttle(self) -> None:
        """全局限速：保证相邻两次请求间隔不小于 ``_min_interval``。"""
        if self._min_interval <= 0:
            return
        loop = asyncio.get_running_loop()
        async with self._slot_lock:
            now = loop.time()
            wait = self._next_slot - now
            if wait > 0:
                await asyncio.sleep(wait)
                now = loop.time()
            self._next_slot = now + self._min_interval

    async def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        """发起 GET 请求并校验高德业务状态。"""
        if not self._api_key:
            raise UpstreamError(
                "地图服务未完成密钥配置，请联系管理员",
                internal_detail={"missing": "AMAP_API_KEY", "path": path},
            )

        if self._client is None:
            await self.start()
        assert self._client is not None

        query = {k: v for k, v in params.items() if v is not None and v != ""}
        query["key"] = self._api_key

        last_error: Exception | None = None
        rate_attempt = 0
        attempt = 0
        while attempt <= self._max_retries:
            try:
                await self._throttle()
                async with self._semaphore:
                    response = await self._client.get(path, params=query)
                response.raise_for_status()
                payload: dict[str, Any] = response.json()
            except httpx.TimeoutException as exc:
                last_error = exc
                logger.warning(
                    "amap_timeout", extra={"path": path, "attempt": attempt + 1}
                )
            except httpx.HTTPError as exc:
                last_error = exc
                logger.warning(
                    "amap_http_error",
                    extra={"path": path, "attempt": attempt + 1, "error": str(exc)},
                )
            else:
                status = _to_str(payload.get("status"))
                if status:
                    if status == "1":
                        return payload
                    info = _to_str(payload.get("info"))
                    infocode = _to_str(payload.get("infocode"))
                else:
                    errcode = payload.get("errcode")
                    if errcode is not None and _to_str(errcode) == "0":
                        return payload
                    info = _to_str(payload.get("errmsg"))
                    infocode = _to_str(errcode)

                if infocode in self._RETRYABLE_INFOCODES and rate_attempt < self._max_rate_retries:
                    rate_attempt += 1
                    logger.warning(
                        "amap_rate_limited",
                        extra={
                            "path": path,
                            "rate_attempt": rate_attempt,
                            "infocode": infocode,
                        },
                    )
                    backoff = 0.6 * (2 ** (rate_attempt - 1)) + random.uniform(0, 0.3)
                    await asyncio.sleep(backoff)
                    continue

                logger.error(
                    "amap_api_error",
                    extra={"path": path, "info": info, "infocode": infocode},
                )
                raise UpstreamError(
                    _friendly_amap_message(info, infocode),
                    internal_detail={"path": path, "info": info, "infocode": infocode},
                )

            if attempt < self._max_retries:
                await asyncio.sleep(0.4 * (2**attempt))
            attempt += 1

        if isinstance(last_error, httpx.TimeoutException):
            raise UpstreamTimeoutError(
                "地图服务请求超时，请稍后重试",
                internal_detail={"path": path},
            ) from last_error
        raise UpstreamError(
            "地图服务暂时不可达，请稍后重试",
            internal_detail={"path": path, "error": str(last_error)},
        ) from last_error

    # ------------------------------------------------------------------
    # 行政区划 / 地理编码
    # ------------------------------------------------------------------
    async def resolve_city(self, city: str) -> tuple[str, str, Location | None]:
        """把城市名解析为 ``(adcode, citycode, 中心坐标)``。

        若城市格式非法或高德行政区划库中不存在该城市，抛出
        :class:`InvalidCityError`（HTTP 422）而非 502。
        """
        key = (city or "").strip()
        if not key or _INVALID_CITY_PATTERN.search(key) or key.isdigit():
            raise InvalidCityError(
                f"无法识别城市「{city}」，请输入有效的中国城市名称",
                detail={"city": city},
            )

        cached = self._city_cache.get(key)
        if cached is not None:
            return cached

        payload = await self._get(
            "/v3/config/district",
            {"keywords": key, "subdistrict": 0, "extensions": "base"},
        )
        districts = payload.get("districts") or []
        if not districts:
            raise InvalidCityError(
                f"无法解析城市「{key}」，请输入有效的中国城市名称",
                detail={"city": key},
            )
        district = districts[0]
        adcode = _to_str(district.get("adcode"))
        citycode = _to_str(district.get("citycode"))
        center = _parse_location(district.get("center"))

        result: tuple[str, str, Location | None] = (adcode, citycode, center)
        self._city_cache[key] = result
        return result

    async def geocode(
        self, address: str, city: str | None = None
    ) -> Location | None:
        """地址转坐标。"""
        payload = await self._get(
            "/v3/geocode/geo", {"address": address, "city": city}
        )
        geocodes = payload.get("geocodes") or []
        if not geocodes:
            return None
        return _parse_location(geocodes[0].get("location"))

    # ------------------------------------------------------------------
    # POI 搜索
    # ------------------------------------------------------------------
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
        """文本搜索 POI。"""
        payload = await self._get(
            "/v3/place/text",
            {
                "keywords": keywords,
                "city": city,
                "types": types,
                "citylimit": "true" if citylimit else "false",
                "offset": min(max(page_size, 1), 25),
                "page": max(page, 1),
                "extensions": "all",
            },
        )
        pois: list[POIInfo] = []
        for raw in payload.get("pois") or []:
            location = _parse_location(raw.get("location"))
            if location is None:
                continue
            biz_ext = raw.get("biz_ext") or {}
            pois.append(
                POIInfo(
                    id=_to_str(raw.get("id")),
                    name=_to_str(raw.get("name")),
                    type=_to_str(raw.get("type")),
                    address=_to_str(raw.get("address")),
                    location=location,
                    tel=_to_str(raw.get("tel")) or None,
                    rating=_parse_float(biz_ext.get("rating")) or None,
                    cost=_parse_float(biz_ext.get("cost")) or None,
                    photos=[
                        _to_str(p.get("url"))
                        for p in (raw.get("photos") or [])
                        if isinstance(p, dict) and p.get("url")
                    ],
                )
            )
        return pois

    async def search_attractions(
        self,
        city: str,
        keywords: str,
        *,
        limit: int = 8,
    ) -> list[POIInfo]:
        """搜索景点（不带 types 参数，避免高德忽略关键词语义）。"""
        pois = await self.search_poi(
            keywords=keywords or "景点",
            city=city,
            types=None,
            page_size=max(limit * 2, 10),
        )
        return [poi for poi in pois if poi.is_attraction_like][:limit]

    async def search_hotels(
        self, city: str, *, keywords: str = "酒店", limit: int = 8
    ) -> list[POIInfo]:
        """搜索酒店。"""
        return await self.search_poi(
            keywords=keywords,
            city=city,
            types=POI_TYPE_HOTEL,
            page_size=limit,
        )

    async def get_poi_detail(self, poi_id: str) -> POIInfo | None:
        """按 POI ID 查询详情。"""
        payload = await self._get(
            "/v3/place/detail", {"id": poi_id, "extensions": "all"}
        )
        pois = payload.get("pois") or []
        if not pois:
            return None
        raw = pois[0]
        location = _parse_location(raw.get("location"))
        if location is None:
            return None
        biz_ext = raw.get("biz_ext") or {}
        return POIInfo(
            id=_to_str(raw.get("id")),
            name=_to_str(raw.get("name")),
            type=_to_str(raw.get("type")),
            address=_to_str(raw.get("address")),
            location=location,
            tel=_to_str(raw.get("tel")) or None,
            rating=_parse_float(biz_ext.get("rating")) or None,
            cost=_parse_float(biz_ext.get("cost")) or None,
            photos=[
                _to_str(p.get("url"))
                for p in (raw.get("photos") or [])
                if isinstance(p, dict) and p.get("url")
            ],
        )

    # ------------------------------------------------------------------
    # 天气
    # ------------------------------------------------------------------
    async def get_weather(self, city: str, *, days: int = 4) -> list[WeatherInfo]:
        """查询天气预报（先将城市名解析为 adcode）。"""
        adcode, _, _ = await self.resolve_city(city)
        payload = await self._get(
            "/v3/weather/weatherInfo",
            {"city": adcode, "extensions": "all"},
        )
        forecasts = payload.get("forecasts") or []
        if not forecasts:
            return []
        casts = forecasts[0].get("casts") or []
        result: list[WeatherInfo] = []
        for cast in casts[:days]:
            result.append(
                WeatherInfo(
                    date=_to_str(cast.get("date")),
                    day_weather=_to_str(cast.get("dayweather")),
                    night_weather=_to_str(cast.get("nightweather")),
                    day_temp=_parse_int(cast.get("daytemp")),
                    night_temp=_parse_int(cast.get("nighttemp")),
                    wind_direction=_to_str(cast.get("daywind")),
                    wind_power=_to_str(cast.get("daypower")),
                )
            )
        return result

    # ------------------------------------------------------------------
    # 路线 / 距离
    # ------------------------------------------------------------------
    @staticmethod
    def _is_unroutable_error(exc: UpstreamError) -> bool:
        """判断异常是否属于坐标周边无道路/超出路网范围等业务无解情况。"""
        internal = exc.internal_detail if isinstance(exc.internal_detail, dict) else {}
        infocode = str(internal.get("infocode") or "").strip()
        info = str(internal.get("info") or "").strip().upper()
        return infocode in _UNROUTABLE_INFOCODES or info in _UNROUTABLE_INFOS

    async def plan_route(
        self,
        origin: Location,
        destination: Location,
        *,
        route_type: str = "driving",
    ) -> RouteInfo | None:
        """规划两点之间的路线；坐标无可行路线时返回 ``None``。"""
        cache_key = (
            f"{origin.longitude:.5f},{origin.latitude:.5f}",
            f"{destination.longitude:.5f},{destination.latitude:.5f}",
            route_type,
        )
        cached = self._route_cache.get(cache_key)
        if cached is not None:
            return cached

        origin_str = f"{origin.longitude},{origin.latitude}"
        destination_str = f"{destination.longitude},{destination.latitude}"

        endpoint_map = {
            "driving": "/v3/direction/driving",
            "walking": "/v3/direction/walking",
            "bicycling": "/v4/direction/bicycling",
        }
        path = endpoint_map.get(route_type, "/v3/direction/driving")

        try:
            payload = await self._get(
                path,
                {
                    "origin": origin_str,
                    "destination": destination_str,
                    "extensions": "all",
                },
            )
        except UpstreamError as exc:
            if self._is_unroutable_error(exc):
                logger.info(
                    "amap_route_unroutable",
                    extra={
                        "route_type": route_type,
                        "origin": origin_str,
                        "destination": destination_str,
                        "internal_detail": exc.internal_detail,
                    },
                )
                return None
            raise

        if route_type == "bicycling":
            paths = (payload.get("data") or {}).get("paths") or []
        else:
            paths = (payload.get("route") or {}).get("paths") or []
        if not paths:
            return None

        best = paths[0]
        distance = _parse_float(best.get("distance"))
        duration = _parse_int(best.get("duration"))

        steps = best.get("steps") or []
        polyline = _join_polylines(
            [_parse_polyline(step.get("polyline")) for step in steps if isinstance(step, dict)]
        )

        label = {"driving": "驾车", "walking": "步行", "bicycling": "骑行"}.get(
            route_type, route_type
        )
        route = RouteInfo(
            distance=distance,
            duration=duration,
            route_type=route_type,
            description=f"{label}约 {distance / 1000:.1f} 公里，预计 {duration // 60} 分钟",
            polyline=polyline,
        )
        self._route_cache[cache_key] = route
        return route

    async def plan_day_route(
        self,
        waypoints: list[Location],
        *,
        route_type: str = "walking",
    ) -> DayRouteInfo | None:
        """按游览顺序把当天景点串成一条完整路线。

        - 少于 2 个点抛 :class:`ValidationError`（422）；
        - 单段无解跳过并标记 ``degraded=True``；
        - 全部段因坐标无解（如海面/无道路）返回 ``None``，与 :meth:`plan_route` 一致；
        - 全部段因上游服务故障（如鉴权/网络/5xx）失败才抛 :class:`UpstreamError`（502）。
        """
        if len(waypoints) < 2:
            raise ValidationError(
                "至少需要 2 个坐标点才能规划路线",
                detail={"waypoints": len(waypoints)},
            )

        segments: list[RouteSegment] = []
        polylines: list[list[tuple[float, float]]] = []
        total_distance = 0.0
        total_duration = 0
        failed = 0
        upstream_failures = 0

        for index in range(len(waypoints) - 1):
            origin = waypoints[index]
            destination = waypoints[index + 1]
            try:
                route = await self.plan_route(
                    origin, destination, route_type=route_type
                )
            except UpstreamError as exc:
                failed += 1
                upstream_failures += 1
                logger.warning(
                    "day_route_segment_failed",
                    extra={
                        "segment": index,
                        "route_type": route_type,
                        "error": exc.message,
                    },
                )
                continue

            if route is None:
                failed += 1
                logger.warning(
                    "day_route_segment_empty",
                    extra={"segment": index, "route_type": route_type},
                )
                continue

            segments.append(
                RouteSegment(
                    distance=route.distance,
                    duration=route.duration,
                    polyline=route.polyline,
                )
            )
            polylines.append(route.polyline)
            total_distance += route.distance
            total_duration += route.duration

        if not segments:
            if upstream_failures > 0:
                raise UpstreamError(
                    "所有分段的路线规划均因上游服务异常失败，请稍后重试",
                    internal_detail={
                        "segments": len(waypoints) - 1,
                        "route_type": route_type,
                        "upstream_failures": upstream_failures,
                    },
                )
            return None

        label = {"driving": "驾车", "walking": "步行", "bicycling": "骑行"}.get(
            route_type, route_type
        )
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

    async def distance_matrix(
        self, origin: Location, destination: Location
    ) -> tuple[float, int]:
        """返回 ``(直线距离米, 预计耗时秒)``。"""
        payload = await self._get(
            "/v3/distance",
            {
                "origins": f"{origin.longitude},{origin.latitude}",
                "destination": f"{destination.longitude},{destination.latitude}",
                "type": 1,
            },
        )
        results = payload.get("results") or []
        if not results:
            return 0.0, 0
        return (
            _parse_float(results[0].get("distance")),
            _parse_int(results[0].get("duration")),
        )

    # ------------------------------------------------------------------
    # 便捷方法
    # ------------------------------------------------------------------
    async def to_hotel(self, poi: POIInfo) -> Hotel:
        """把酒店 POI 转换成 Hotel 模型。"""
        cost = int(poi.cost) if poi.cost else 0
        return Hotel(
            name=poi.name,
            address=poi.address,
            location=poi.location,
            price_range=f"约 {cost} 元/晚" if cost else "",
            rating=f"{poi.rating:.1f}" if poi.rating else "",
            distance="",
            type="酒店",
            estimated_cost=cost,
            tel=poi.tel,
            poi_id=poi.id,
        )


# ----------------------------------------------------------------------
# 单例管理
# ----------------------------------------------------------------------
_client: AmapClient | None = None


def get_amap_client() -> AmapClient:
    """获取全局高德客户端（惰性创建）。"""
    global _client
    if _client is None:
        _client = AmapClient()
    return _client


async def close_amap_client() -> None:
    """关闭全局客户端（应用关停时调用）。"""
    global _client
    if _client is not None:
        await _client.close()
        _client = None
