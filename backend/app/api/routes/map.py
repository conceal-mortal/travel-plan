"""地图服务 API 路由（POI / 天气 / 路线）。"""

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
    RouteInfo,
    RouteRequest,
    RouteResponse,
    WeatherResponse,
)
from ...services.amap_service import get_amap_client

logger = get_logger(__name__)

router = APIRouter(prefix="/map", tags=["地图服务"])


@router.get(
    "/poi",
    response_model=POISearchResponse,
    summary="搜索 POI",
    responses={
        422: {"model": ErrorResponse, "description": "参数校验失败或城市无法解析"},
        502: {"model": ErrorResponse},
    },
)
async def search_poi(
    keywords: str = Query(
        ..., min_length=1, max_length=50, description="搜索关键词", examples=["西湖"]
    ),
    city: str = Query(
        ..., min_length=1, max_length=40, description="城市", examples=["杭州"]
    ),
    citylimit: bool = Query(True, description="是否限制在城市范围内"),
) -> POISearchResponse:
    """搜索 POI（前置校验城市合法性，防止无效城市消耗外部配额）。"""
    client = get_amap_client()
    adcode, _, _ = await client.resolve_city(city)
    pois = await client.search_poi(
        keywords=keywords, city=adcode or city, citylimit=citylimit
    )
    return POISearchResponse(
        success=bool(pois),
        message=f"找到 {len(pois)} 个结果" if pois else "未找到匹配的 POI",
        data=pois,
    )


@router.get(
    "/weather",
    response_model=WeatherResponse,
    summary="查询天气",
    responses={
        422: {"model": ErrorResponse, "description": "参数校验失败或城市无法解析"},
        502: {"model": ErrorResponse},
    },
)
async def get_weather(
    city: str = Query(
        ..., min_length=1, max_length=40, description="城市名称", examples=["杭州"]
    ),
    days: int = Query(4, ge=1, le=4, description="预报天数"),
) -> WeatherResponse:
    """查询天气预报。"""
    client = get_amap_client()
    weather = await client.get_weather(city, days=days)
    return WeatherResponse(
        success=bool(weather),
        message=f"获取到 {len(weather)} 天预报" if weather else "未获取到天气预报",
        data=weather,
    )


@router.post(
    "/route",
    response_model=RouteResponse,
    summary="规划路线",
    responses={
        422: {"model": ErrorResponse, "description": "参数校验失败"},
        502: {"model": ErrorResponse},
    },
)
async def plan_route(request: RouteRequest) -> RouteResponse:
    """规划两点之间的路线。"""
    client = get_amap_client()
    origin = Location(
        longitude=request.origin_longitude, latitude=request.origin_latitude
    )
    destination = Location(
        longitude=request.destination_longitude, latitude=request.destination_latitude
    )
    route: RouteInfo | None = await client.plan_route(
        origin, destination, route_type=request.route_type
    )
    if route is None:
        return RouteResponse(
            success=False, message="未找到可行路线", data=None
        )
    return RouteResponse(success=True, message="路线规划成功", data=route)


@router.post(
    "/day-route",
    response_model=DayRouteResponse,
    summary="按天规划路线",
    description=(
        "把当天所有景点按游览顺序串成一条完整路线，返回沿真实道路的 polyline。"
        "前端切换天数时只需调用一次，避免逐段请求撞上高德 QPS 上限。"
    ),
    responses={
        422: {"model": ErrorResponse, "description": "参数校验失败"},
        502: {"model": ErrorResponse},
    },
)
async def plan_day_route(request: DayRouteRequest) -> DayRouteResponse:
    """按天规划路线（当天景点串联；所有分段无解时与 /route 一致做业务降级）。"""
    client = get_amap_client()
    route = await client.plan_day_route(
        request.waypoints, route_type=request.route_type
    )
    if route is None:
        return DayRouteResponse(
            success=False,
            message="未找到可行路线",
            data=None,
        )
    return DayRouteResponse(
        success=True,
        message="按天路线规划成功",
        data=route,
    )


@router.get(
    "/health",
    summary="地图服务健康检查",
    description="真实探测高德 REST API 连通性；不可用时返回 503",
)
async def health_check(response: Response) -> dict[str, object]:
    """健康检查。"""
    client = get_amap_client()
    try:
        adcode, citycode, _center = await client.resolve_city("北京")
    except AppError as exc:
        logger.warning(
            "map_health_failed",
            extra={"error": exc.message, "internal_detail": exc.internal_detail},
        )
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "unhealthy",
            "service": "map-service",
            "reason": exc.message,
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning("map_health_failed", extra={"error": str(exc)})
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "unhealthy",
            "service": "map-service",
            "reason": "上游地图服务不可用",
        }

    return {
        "status": "healthy",
        "service": "map-service",
        "provider": "amap-rest",
        "sample": {"adcode": adcode, "citycode": citycode},
    }
