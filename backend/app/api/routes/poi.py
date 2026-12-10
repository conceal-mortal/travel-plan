"""POI 与图片 API 路由。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status

from ...models.schemas import ErrorResponse, POIDetailResponse, POISearchResponse, PhotoResponse
from ...services.amap_service import get_amap_client
from ...services.unsplash_service import get_unsplash_client

router = APIRouter(prefix="/poi", tags=["POI"])


@router.get(
    "/search",
    response_model=POISearchResponse,
    summary="搜索 POI",
    responses={422: {"model": ErrorResponse, "description": "参数校验失败或城市无法解析"}, 502: {"model": ErrorResponse}},
)
async def search_poi(
    keywords: str = Query(..., min_length=1, max_length=50),
    city: str = Query(..., min_length=1, max_length=40),
    citylimit: bool = Query(True),
    limit: int = Query(10, ge=1, le=25),
) -> POISearchResponse:
    client = get_amap_client()
    adcode, _, _ = await client.resolve_city(city)
    pois = await client.search_poi(keywords=keywords, city=adcode or city, citylimit=citylimit, page_size=limit)
    return POISearchResponse(success=True, message=f"找到 {len(pois)} 个结果", data=pois)


@router.get(
    "/detail/{poi_id}",
    response_model=POIDetailResponse,
    summary="获取 POI 详情",
    responses={404: {"model": ErrorResponse, "description": "POI 不存在"}, 502: {"model": ErrorResponse}},
)
async def get_poi_detail(poi_id: str) -> POIDetailResponse:
    poi = await get_amap_client().get_poi_detail(poi_id)
    if poi is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"POI {poi_id} 不存在")
    return POIDetailResponse(success=True, message="获取 POI 详情成功", data=poi)


@router.get("/photo", response_model=PhotoResponse, summary="获取景点图片")
async def get_attraction_photo(name: str = Query(..., min_length=1, max_length=80)) -> PhotoResponse:
    client = get_unsplash_client()
    if not client.enabled:
        return PhotoResponse(success=True, message="未配置 Unsplash，返回空图片", data={"name": name, "photo_url": None})
    photo_url = await client.get_photo_url(f"{name} China landmark") or await client.get_photo_url(name)
    return PhotoResponse(success=True, message="获取图片成功" if photo_url else "未找到匹配图片", data={"name": name, "photo_url": photo_url})
