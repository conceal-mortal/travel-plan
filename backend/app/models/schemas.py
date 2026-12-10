"""数据模型定义（Pydantic v2）。"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MealType = Literal["breakfast", "lunch", "dinner", "snack"]
RouteType = Literal["driving", "walking", "bicycling"]
_ATTRACTION_CATEGORIES: frozenset[str] = frozenset(
    {"风景名胜", "科教文化服务", "购物服务", "体育休闲服务", "休闲娱乐"}
)


class TripRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "city": "杭州",
                "start_date": "2026-11-01",
                "end_date": "2026-11-03",
                "transportation": "公共交通",
                "accommodation": "经济型酒店",
                "preferences": ["历史文化", "美食"],
                "free_text_input": "希望多安排一些博物馆",
            }
        }
    )

    city: str = Field(..., min_length=1, max_length=40, description="目的地城市")
    start_date: date = Field(..., description="开始日期 YYYY-MM-DD")
    end_date: date = Field(..., description="结束日期 YYYY-MM-DD")
    transportation: str = Field(default="公共交通", max_length=30, description="交通方式")
    accommodation: str = Field(default="经济型酒店", max_length=30, description="住宿偏好")
    preferences: list[str] = Field(default_factory=list, description="旅行偏好标签")
    free_text_input: str = Field(default="", max_length=500, description="额外要求")

    @field_validator("city", "transportation", "accommodation", mode="before")
    @classmethod
    def _strip_text(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v

    @field_validator("preferences", mode="before")
    @classmethod
    def _normalize_preferences(cls, v: object) -> object:
        if v is None:
            return []
        if isinstance(v, str):
            return [p.strip() for p in v.split(",") if p.strip()]
        return v

    @model_validator(mode="after")
    def _check_date_order(self) -> TripRequest:
        if self.end_date < self.start_date:
            raise ValueError("结束日期不能早于开始日期")
        if self.travel_days > 30:
            raise ValueError("行程天数不能超过 30 天")
        return self

    @property
    def travel_days(self) -> int:
        return (self.end_date - self.start_date).days + 1

    @property
    def date_list(self) -> list[date]:
        return [self.start_date + timedelta(days=i) for i in range(self.travel_days)]


class POISearchRequest(BaseModel):
    keywords: str = Field(..., min_length=1, max_length=50)
    city: str = Field(..., min_length=1, max_length=40)
    citylimit: bool = True


class RouteRequest(BaseModel):
    origin_longitude: float = Field(..., ge=-180, le=180)
    origin_latitude: float = Field(..., ge=-90, le=90)
    destination_longitude: float = Field(..., ge=-180, le=180)
    destination_latitude: float = Field(..., ge=-90, le=90)
    route_type: RouteType = "driving"


class Location(BaseModel):
    longitude: float = Field(..., ge=-180, le=180, description="经度")
    latitude: float = Field(..., ge=-90, le=90, description="纬度")


class POIInfo(BaseModel):
    id: str = Field(default="", description="POI ID")
    name: str = Field(..., description="名称")
    type: str = Field(default="", description="类型")
    address: str = Field(default="", description="地址")
    location: Location = Field(..., description="经纬度坐标")
    tel: str | None = Field(default=None, description="电话")
    rating: float | None = Field(default=None, description="评分")
    cost: float | None = Field(default=None, description="人均消费")
    photos: list[str] = Field(default_factory=list, description="图片 URL 列表")

    @property
    def top_category(self) -> str:
        return (self.type or "").split(";")[0].strip()

    @property
    def is_attraction_like(self) -> bool:
        return self.top_category in _ATTRACTION_CATEGORIES


class Attraction(BaseModel):
    name: str = Field(..., description="景点名称")
    address: str = Field(default="", description="地址")
    location: Location = Field(..., description="经纬度坐标")
    visit_duration: int = Field(default=120, ge=10, le=600, description="建议游览分钟数")
    description: str = Field(default="", description="景点描述")
    category: str = Field(default="景点", description="景点类别")
    rating: float | None = Field(default=None, description="评分")
    photos: list[str] = Field(default_factory=list, description="图片 URL 列表")
    poi_id: str = Field(default="", description="高德 POI ID")
    image_url: str | None = Field(default=None, description="封面图片 URL")
    ticket_price: int = Field(default=0, ge=0, description="门票价格（元）")


class Meal(BaseModel):
    type: MealType = Field(..., description="餐饮类型")
    name: str = Field(..., description="餐饮名称")
    address: str | None = Field(default=None, description="地址")
    location: Location | None = Field(default=None, description="经纬度坐标")
    description: str | None = Field(default=None, description="描述")
    estimated_cost: int = Field(default=0, ge=0, description="预估费用（元）")


class Hotel(BaseModel):
    name: str = Field(..., description="酒店名称")
    address: str = Field(default="", description="酒店地址")
    location: Location | None = Field(default=None, description="酒店位置")
    price_range: str = Field(default="", description="价格范围")
    rating: str = Field(default="", description="评分")
    distance: str = Field(default="", description="距离景点距离")
    type: str = Field(default="", description="酒店类型")
    estimated_cost: int = Field(default=0, ge=0, description="预估费用（元/晚）")
    tel: str | None = Field(default=None, description="电话")
    poi_id: str = Field(default="", description="高德 POI ID")


class DayPlan(BaseModel):
    date: str = Field(..., description="日期 YYYY-MM-DD")
    day_index: int = Field(..., ge=0, description="第几天（从 0 开始）")
    description: str = Field(..., description="当日行程描述")
    transportation: str = Field(default="公共交通", description="交通方式")
    accommodation: str = Field(default="", description="住宿")
    hotel: Hotel | None = Field(default=None, description="推荐酒店")
    attractions: list[Attraction] = Field(default_factory=list, description="景点列表")
    meals: list[Meal] = Field(default_factory=list, description="餐饮列表")
    tips: list[str] = Field(default_factory=list, description="当日提示")


class WeatherInfo(BaseModel):
    date: str = Field(..., description="日期 YYYY-MM-DD")
    day_weather: str = Field(default="", description="白天天气")
    night_weather: str = Field(default="", description="夜间天气")
    day_temp: int = Field(default=0, description="白天温度（摄氏度）")
    night_temp: int = Field(default=0, description="夜间温度（摄氏度）")
    wind_direction: str = Field(default="", description="风向")
    wind_power: str = Field(default="", description="风力")

    @field_validator("day_temp", "night_temp", mode="before")
    @classmethod
    def _parse_temperature(cls, v: object) -> object:
        if isinstance(v, str):
            cleaned = v.replace("°C", "").replace("℃", "").replace("°", "").strip()
            try:
                return int(float(cleaned)) if cleaned else 0
            except ValueError:
                return 0
        return v


class Budget(BaseModel):
    total_attractions: int = Field(default=0, ge=0)
    total_hotels: int = Field(default=0, ge=0)
    total_meals: int = Field(default=0, ge=0)
    total_transportation: int = Field(default=0, ge=0)
    total: int = Field(default=0, ge=0)
    currency: str = Field(default="CNY")


class TripPlan(BaseModel):
    city: str = Field(..., description="目的地城市")
    start_date: str = Field(..., description="开始日期")
    end_date: str = Field(..., description="结束日期")
    days: list[DayPlan] = Field(..., min_length=1, description="每日行程")
    weather_info: list[WeatherInfo] = Field(default_factory=list, description="天气信息")
    overall_suggestions: str = Field(default="", description="总体建议")
    budget: Budget | None = Field(default=None, description="预算信息")
    meta: dict[str, object] = Field(default_factory=dict, description="生成元数据")


class RouteInfo(BaseModel):
    distance: float = Field(..., ge=0, description="距离（米）")
    duration: int = Field(..., ge=0, description="耗时（秒）")
    route_type: str = Field(..., description="路线类型")
    description: str = Field(default="", description="路线描述")
    polyline: list[tuple[float, float]] = Field(default_factory=list, description="路径点（经度, 纬度）")


class RouteSegment(BaseModel):
    distance: float = Field(default=0.0, ge=0, description="距离（米）")
    duration: int = Field(default=0, ge=0, description="耗时（秒）")
    polyline: list[tuple[float, float]] = Field(default_factory=list, description="该段路径点（经度, 纬度）")


class DayRouteRequest(BaseModel):
    waypoints: list[Location] = Field(..., min_length=2, max_length=12, description="当天景点坐标（至少 2 个）")
    route_type: RouteType = Field(default="walking", description="出行方式，市内默认步行")

    @model_validator(mode="after")
    def _check_distinct_waypoints(self) -> DayRouteRequest:
        distinct = {(round(p.longitude, 5), round(p.latitude, 5)) for p in self.waypoints}
        if len(distinct) < 2:
            raise ValueError("坐标点不能全部相同，请至少提供 2 个不同位置")
        return self


class DayRouteInfo(BaseModel):
    route_type: str = Field(..., description="路线类型")
    distance: float = Field(default=0.0, ge=0, description="总距离（米）")
    duration: int = Field(default=0, ge=0, description="总耗时（秒）")
    polyline: list[tuple[float, float]] = Field(default_factory=list, description="合并后的完整路径点")
    segments: list[RouteSegment] = Field(default_factory=list, description="逐段明细")
    degraded: bool = Field(default=False, description="是否存在规划失败的分段")
    description: str = Field(default="", description="路线描述")


class TripPlanResponse(BaseModel):
    success: bool = True
    message: str = ""
    data: TripPlan | None = None
    request_id: str | None = None


class POISearchResponse(BaseModel):
    success: bool = True
    message: str = ""
    data: list[POIInfo] = Field(default_factory=list)


class RouteResponse(BaseModel):
    success: bool = True
    message: str = ""
    data: RouteInfo | None = None


class WeatherResponse(BaseModel):
    success: bool = True
    message: str = ""
    data: list[WeatherInfo] = Field(default_factory=list)


class DayRouteResponse(BaseModel):
    success: bool = True
    message: str = ""
    data: DayRouteInfo | None = None


class POIDetailResponse(BaseModel):
    success: bool = True
    message: str = ""
    data: POIInfo | None = None


class PhotoResponse(BaseModel):
    success: bool = True
    message: str = ""
    data: dict[str, str | None] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    success: bool = False
    code: str = "internal_error"
    message: str
    detail: object | None = None
    request_id: str | None = None
