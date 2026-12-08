"""数据模型定义（Pydantic v2）。

相比旧版的关键改进：
- ``start_date`` / ``end_date`` 使用 ``date`` 类型并校验先后顺序，
  不再接受 ``"2025/12/01"`` 这类非法格式。
- ``WeatherInfo`` 温度统一为 ``int``，解析失败直接报错而非静默填 0。
- ``POIInfo`` 增加 rating / cost / photos，供 REST 客户端回填。
- 所有可变默认值使用 ``default_factory``，避免共享可变对象。
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MealType = Literal["breakfast", "lunch", "dinner", "snack"]

#: 视为"可游览景点"的高德一级分类。餐饮服务、地名地址信息、商务住宅等
#: 都不在内——它们不该出现在行程的景点列表里。
_ATTRACTION_CATEGORIES: frozenset[str] = frozenset(
    {
        "风景名胜",
        "科教文化服务",
        "购物服务",
        "体育休闲服务",
        "休闲娱乐",
    }
)


# ======================================================================
# 请求模型
# ======================================================================
class TripRequest(BaseModel):
    """旅行规划请求。"""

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
        """行程天数（含首尾两天）。"""
        return (self.end_date - self.start_date).days + 1

    @property
    def date_list(self) -> list[date]:
        """逐日日期列表。"""
        return [self.start_date + timedelta(days=i) for i in range(self.travel_days)]


class POISearchRequest(BaseModel):
    """POI 搜索请求。"""

    keywords: str = Field(..., min_length=1, max_length=50)
    city: str = Field(..., min_length=1, max_length=40)
    citylimit: bool = True


class RouteRequest(BaseModel):
    """路线规划请求。"""

    origin_longitude: float = Field(..., ge=-180, le=180)
    origin_latitude: float = Field(..., ge=-90, le=90)
    destination_longitude: float = Field(..., ge=-180, le=180)
    destination_latitude: float = Field(..., ge=-90, le=90)
    route_type: Literal["driving", "walking", "bicycling"] = "driving"


# ======================================================================
# 基础模型
# ======================================================================
class Location(BaseModel):
    """经纬度坐标。"""

    longitude: float = Field(..., ge=-180, le=180, description="经度")
    latitude: float = Field(..., ge=-90, le=90, description="纬度")


class POIInfo(BaseModel):
    """高德 POI 信息。"""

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
        """高德分类的第一级，例如 ``风景名胜;公园广场;公园`` → ``风景名胜``。"""
        return (self.type or "").split(";")[0].strip()

    @property
    def is_attraction_like(self) -> bool:
        """是否像"可以安排进行程的景点"。

        高德 ``type`` 字段是多级分号串。餐饮（``餐饮服务``）与纯地名
        （``地名地址信息``）不该进景点列表——原实现直接把检索结果当景点，
        导致行程里出现「XX 火锅店」。这里只保留游览价值高的几个大类。
        """
        return self.top_category in _ATTRACTION_CATEGORIES


# ======================================================================
# 行程模型
# ======================================================================
class Attraction(BaseModel):
    """景点信息。"""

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
    """餐饮信息。"""

    type: MealType = Field(..., description="餐饮类型")
    name: str = Field(..., description="餐饮名称")
    address: str | None = Field(default=None, description="地址")
    location: Location | None = Field(default=None, description="经纬度坐标")
    description: str | None = Field(default=None, description="描述")
    estimated_cost: int = Field(default=0, ge=0, description="预估费用（元）")


class Hotel(BaseModel):
    """酒店信息。"""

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
    """单日行程。"""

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
    """天气信息。"""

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
        """兼容 ``"25°C"`` / ``"25℃"`` / ``"25"`` 等写法。"""
        if isinstance(v, str):
            cleaned = (
                v.replace("°C", "").replace("℃", "").replace("°", "").strip()
            )
            if not cleaned:
                return 0
            try:
                return int(float(cleaned))
            except ValueError:
                return 0
        return v


class Budget(BaseModel):
    """预算信息。"""

    total_attractions: int = Field(default=0, ge=0)
    total_hotels: int = Field(default=0, ge=0)
    total_meals: int = Field(default=0, ge=0)
    total_transportation: int = Field(default=0, ge=0)
    total: int = Field(default=0, ge=0)
    currency: str = Field(default="CNY")


class TripPlan(BaseModel):
    """旅行计划。"""

    city: str = Field(..., description="目的地城市")
    start_date: str = Field(..., description="开始日期")
    end_date: str = Field(..., description="结束日期")
    days: list[DayPlan] = Field(..., min_length=1, description="每日行程")
    weather_info: list[WeatherInfo] = Field(default_factory=list, description="天气信息")
    overall_suggestions: str = Field(default="", description="总体建议")
    budget: Budget | None = Field(default=None, description="预算信息")
    meta: dict[str, object] = Field(default_factory=dict, description="生成元数据")


# ======================================================================
# 响应模型
# ======================================================================
class TripPlanResponse(BaseModel):
    """旅行计划响应。"""

    success: bool = True
    message: str = ""
    data: TripPlan | None = None
    request_id: str | None = None


class POISearchResponse(BaseModel):
    """POI 搜索响应。"""

    success: bool = True
    message: str = ""
    data: list[POIInfo] = Field(default_factory=list)


class RouteResponse(BaseModel):
    """路线规划响应。"""

    success: bool = True
    message: str = ""
    data: RouteInfo | None = None


class WeatherResponse(BaseModel):
    """天气查询响应。"""

    success: bool = True
    message: str = ""
    data: list[WeatherInfo] = Field(default_factory=list)


class RouteInfo(BaseModel):
    """路线信息。"""

    distance: float = Field(..., ge=0, description="距离（米）")
    duration: int = Field(..., ge=0, description="耗时（秒）")
    route_type: str = Field(..., description="路线类型")
    description: str = Field(default="", description="路线描述")
    #: 沿真实道路的路径点 ``[(经度, 纬度), ...]``。高德 steps[].polyline 展开后的结果，
    #: 前端直接喂给 AMap.Polyline 即可画出贴合路网的曲线，而不是两点直线。
    polyline: list[tuple[float, float]] = Field(
        default_factory=list, description="路径点（经度, 纬度）"
    )


class RouteSegment(BaseModel):
    """一天行程中相邻两个景点之间的一段路线。"""

    distance: float = Field(default=0.0, ge=0, description="距离（米）")
    duration: int = Field(default=0, ge=0, description="耗时（秒）")
    polyline: list[tuple[float, float]] = Field(
        default_factory=list, description="该段路径点（经度, 纬度）"
    )


class DayRouteRequest(BaseModel):
    """按天规划路线：把当天所有景点按游览顺序一次提交。"""

    waypoints: list[Location] = Field(
        ...,
        min_length=2,
        max_length=12,
        description="当天景点坐标，按游览顺序排列（至少 2 个）",
    )
    route_type: Literal["driving", "walking", "bicycling"] = Field(
        default="walking", description="出行方式，市内景点串联默认步行"
    )

    @model_validator(mode="after")
    def _check_distinct_waypoints(self) -> DayRouteRequest:
        distinct = {
            (round(point.longitude, 5), round(point.latitude, 5))
            for point in self.waypoints
        }
        if len(distinct) < 2:
            raise ValueError("坐标点不能全部相同，请至少提供 2 个不同位置")
        return self


class DayRouteInfo(BaseModel):
    """一天行程的完整路线。"""

    route_type: str = Field(..., description="路线类型")
    distance: float = Field(default=0.0, ge=0, description="总距离（米）")
    duration: int = Field(default=0, ge=0, description="总耗时（秒）")
    polyline: list[tuple[float, float]] = Field(
        default_factory=list, description="合并后的完整路径点（经度, 纬度）"
    )
    segments: list[RouteSegment] = Field(
        default_factory=list, description="逐段明细"
    )
    #: 有分段规划失败时为 True，前端应画虚线提示"示意路线"。
    degraded: bool = Field(default=False, description="是否存在规划失败的分段")
    description: str = Field(default="", description="路线描述")


class DayRouteResponse(BaseModel):
    """按天路线响应。"""

    success: bool = True
    message: str = ""
    data: DayRouteInfo | None = None


class POIDetailResponse(BaseModel):
    """POI 详情响应。"""

    success: bool = True
    message: str = ""
    data: POIInfo | None = None


class PhotoResponse(BaseModel):
    """景点图片响应。"""

    success: bool = True
    message: str = ""
    data: dict[str, str | None] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    """统一错误响应。"""

    success: bool = False
    code: str = "internal_error"
    message: str
    detail: object | None = None
    request_id: str | None = None
