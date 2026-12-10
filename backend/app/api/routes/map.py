"""地图服务 API 路由（POI / 天气 / 路线 / 健康检查）。"""

from __future__ import annotations

from fastapi import APIRouter, Query, Response, status

from ...core.errors import AppError
from ...core.logging import get_logger
from ...models.schemas import (
    DayRouteRequest,
    DayRouteResponse,
    ErrorResponse,
    Location,
    POISearchResponse,
    RouteRequest,
    RouteResponse,
    WeatherResponse,
)
from ...services.amap_service import get_amap_client

logger = get_logger(__name__)
router = APIRouter(prefix="/map", tags=["地图服务"])
_ERR = {422: {"model": ErrorResponse, "description": "参数校验失败或城市无法解析"}, 502: {"model": ErrorResponse}}


@router.get("/poi", response_model=POISearchResponse, summary="搜索 POI", responses=_ERR)
async def search_poi(
    keywords: str = Query(..., min_length=1, max_length=50, examples=["西湖"]),
    city: str = Query(..., min_length=1, max_length=40, examples=["杭州"]),
    citylimit: bool = Query(True),
) -> POISearchResponse:
    client = get_amap_client()
    adcode, _, _ = await client.resolve_city(city)
    pois = await client.search_poi(keywords=keywords, city=adcode or city, citylimit=citylimit)
    return POISearchResponse(success=bool(pois), message=f"找到 {len(pois)} 个结果" if pois else "未找到匹配的 POI", data=pois)


@router.get("/weather", response_model=WeatherResponse, summary="查询天气", responses=_ERR)
async def get_weather(
    city: str = Query(..., min_length=1, max_length=40, examples=["杭州"]),
    days: int = Query(4, ge=1, le=4),
) -> WeatherResponse:
    weather = await get_amap_client().get_weather(city, days=days)
    return WeatherResponse(success=bool(weather), message=f"获取到 {len(weather)} 天预报" if weather else "未获取到天气预报", data=weather)


@router.post("/route", response_model=RouteResponse, summary="规划路线", responses=_ERR)
async def plan_route(request: RouteRequest) -> RouteResponse:
    route = await get_amap_client().plan_route(
        Location(longitude=request.origin_longitude, latitude=request.origin_latitude),
        Location(longitude=request.destination_longitude, latitude=request.destination_latitude),
        route_type=request.route_type,
    )
    return RouteResponse(success=route is not None, message="路线规划成功" if route else "未找到可行路线", data=route)


@router.post("/day-route", response_model=DayRouteResponse, summary="按天规划路线", responses=_ERR)
async def plan_day_route(request: DayRouteRequest) -> DayRouteResponse:
    route = await get_amap_client().plan_day_route(request.waypoints, route_type=request.route_type)
    return DayRouteResponse(success=route is not None, message="按天路线规划成功" if route else "未找到可行路线", data=route)


@router.get("/health", summary="地图服务健康检查")
async def health_check(response: Response) -> dict[str, object]:
    try:
        adcode, citycode, _ = await get_amap_client().resolve_city("北京")
    except AppError as exc:
        logger.warning("map_health_failed", extra={"error": exc.message, "internal_detail": exc.internal_detail})
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unhealthy", "service": "map-service", "reason": exc.message}
    except Exception:  # noqa: BLE001
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unhealthy", "service": "map-service", "reason": "上游地图服务不可用"}
    return {"status": "healthy", "service": "map-service", "provider": "amap-rest", "sample": {"adcode": adcode, "citycode": citycode}}
