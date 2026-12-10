"""LangGraph 工作流节点实现（高德提供真实地理数据，LLM 负责结构化编排）。"""

from __future__ import annotations

import asyncio
import math
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from ..core.errors import InvalidCityError, PlanGenerationError, UpstreamError
from ..core.logging import get_logger
from ..models.schemas import Attraction, Budget, DayPlan, Hotel, Meal, POIInfo, TripPlan, WeatherInfo
from ..services.amap_service import get_amap_client
from ..services.llm_service import get_structured_model
from .state import TripPlannerState

logger = get_logger(__name__)

PREFERENCE_KEYWORDS: dict[str, list[str]] = {
    "历史文化": ["博物馆", "古迹"],
    "自然风光": ["公园", "风景名胜"],
    "美食": ["美食街", "小吃街"],
    "购物": ["商业街", "购物中心"],
    "艺术": ["美术馆", "艺术馆"],
    "休闲": ["古镇", "茶馆"],
}
MAX_KEYWORDS = 4
MAX_ATTRACTION_DISTANCE_KM = 40.0

_PLANNER_SYSTEM_PROMPT = (
    "你是资深旅行规划师。规则：1.只能从【候选景点】【候选酒店】中挑选，禁止虚构名称；"
    "2.每天安排2-3个就近景点避免折返；3.每天含早午晚餐；4.参考天气（雨天优先室内）；"
    "5.结合用户偏好排序；6.人民币估算预算，未知门票填0；7.中文自然具体。严格按结构化格式输出。"
)


def _haversine_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 12742.0 * math.asin(math.sqrt(h))


def _preference_keywords(preferences: list[str]) -> list[str]:
    buckets = [list(PREFERENCE_KEYWORDS[p]) if p in PREFERENCE_KEYWORDS else [p] for p in preferences]
    keywords: list[str] = []
    idx = 0
    while len(keywords) < MAX_KEYWORDS and any(idx < len(b) for b in buckets):
        for b in buckets:
            if idx < len(b) and len(keywords) < MAX_KEYWORDS:
                keywords.append(b[idx])
        idx += 1
    return list(dict.fromkeys(keywords)) or ["景点"]


class _LLMAttractionPick(BaseModel):
    name: str = Field(description="候选列表中的景点名")
    visit_duration: int = Field(default=120, description="游览分钟数")
    description: str = Field(default="", description="一句话亮点")
    ticket_price: int = Field(default=0, description="门票（元），未知填0")


class _LLMMeal(BaseModel):
    type: str = Field(description="breakfast / lunch / dinner")
    name: str = Field(description="餐厅或菜品")
    description: str = Field(default="", description="推荐理由")
    estimated_cost: int = Field(default=0, description="人均费用（元）")


class _LLMDay(BaseModel):
    day_index: int = Field(description="第几天，从0开始")
    description: str = Field(description="当日行程概述")
    transportation: str = Field(default="公共交通")
    accommodation: str = Field(default="")
    hotel_name: str = Field(default="", description="候选酒店名")
    attractions: list[_LLMAttractionPick] = Field(description="当天景点，2-3个")
    meals: list[_LLMMeal] = Field(default_factory=list)
    tips: list[str] = Field(default_factory=list)


class _LLMBudget(BaseModel):
    total_attractions: int = 0
    total_hotels: int = 0
    total_meals: int = 0
    total_transportation: int = 0


class _LLMPlan(BaseModel):
    days: list[_LLMDay]
    overall_suggestions: str = ""
    budget: _LLMBudget | None = None


def _format_candidates(state: TripPlannerState) -> str:
    lines = ["【候选景点】"] + [
        f"{i}. {p.name}|{p.address or '未知'}|评分{f'{p.rating:.1f}' if p.rating else '-'}|{p.type}"
        for i, p in enumerate(state.get("attractions") or [], 1)
    ]
    lines += ["", "【候选酒店】"] + [
        f"{i}. {p.name}|{p.address or '未知'}|评分{f'{p.rating:.1f}' if p.rating else '-'}|{f'{p.cost:.0f}元' if p.cost else '-'}"
        for i, p in enumerate(state.get("hotels") or [], 1)
    ]
    if weather := (state.get("weather") or []):
        lines += ["", "【天气预报】"] + [
            f"{w.date}:白{w.day_weather}{w.day_temp}℃ 夜{w.night_weather}{w.night_temp}℃ {w.wind_direction}{w.wind_power}"
            for w in weather
        ]
    return "\n".join(lines)


async def resolve_city_node(state: TripPlannerState) -> dict[str, Any]:
    city = state["city"]
    client = get_amap_client()
    try:
        adcode, citycode, center = await client.resolve_city(city)
    except InvalidCityError:
        raise
    except UpstreamError as exc:
        logger.error("resolve_city_failed", extra={"city": city, "error": exc.message})
        return {"adcode": "", "citycode": "", "city_center": None, "warnings": [f"无法解析城市「{city}」的行政区划：{exc.message}"]}
    return {
        "adcode": adcode,
        "citycode": citycode,
        "city_center": {"longitude": center.longitude, "latitude": center.latitude} if center else None,
    }


async def fetch_attractions_node(state: TripPlannerState) -> dict[str, Any]:
    city_query = state.get("adcode") or state["city"]
    keywords = _preference_keywords([p for p in (state.get("preferences") or []) if p])
    client = get_amap_client()
    results = await asyncio.gather(*(client.search_attractions(city_query, kw, limit=10) for kw in keywords), return_exceptions=True)

    merged: list[POIInfo] = []
    seen: set[str] = set()
    warnings: list[str] = []
    for kw, res in zip(keywords, results):
        if isinstance(res, BaseException):
            warnings.append(f"景点检索失败（{kw}）：{getattr(res, 'message', None) or str(res)}")
            continue
        for poi in res:
            key = poi.id or poi.name
            if key not in seen:
                seen.add(key)
                merged.append(poi)

    if not merged:
        return {"attractions": [], "warnings": warnings + ["未检索到景点数据"]}

    center = state.get("city_center") or {}
    clon, clat = center.get("longitude"), center.get("latitude")
    if clon is not None and clat is not None:
        in_range = [p for p in merged if _haversine_km(clon, clat, p.location.longitude, p.location.latitude) <= MAX_ATTRACTION_DISTANCE_KM]
        if not in_range:
            warnings.append(f"检索到的景点均距市中心超过 {MAX_ATTRACTION_DISTANCE_KM:.0f} 公里")
        else:
            merged = in_range
    return {"attractions": merged[:12], "warnings": warnings}


async def fetch_hotels_node(state: TripPlannerState) -> dict[str, Any]:
    try:
        pois = await get_amap_client().search_hotels(state.get("adcode") or state["city"], limit=6)
    except UpstreamError as exc:
        return {"hotels": [], "warnings": [f"酒店检索失败：{exc.message}"]}
    return {"hotels": pois}


async def fetch_weather_node(state: TripPlannerState) -> dict[str, Any]:
    date_list = state.get("date_list") or []
    try:
        weather = await get_amap_client().get_weather(state["city"])
    except UpstreamError as exc:
        return {"weather": [], "warnings": [f"天气查询失败：{exc.message}"]}
    if not weather:
        return {"weather": [], "warnings": ["未获取到天气预报"]}
    in_range = [w for w in weather if w.date in date_list]
    if not in_range:
        return {
            "weather": [],
            "warnings": [f"行程日期（{state.get('start_date')} 起）超出高德天气预报范围（{weather[0].date} ~ {weather[-1].date}），行程未参考天气因素"],
        }
    return {"weather": in_range}


async def generate_plan_node(state: TripPlannerState) -> dict[str, Any]:
    if not state.get("attractions"):
        raise PlanGenerationError("没有可用的景点数据，无法生成行程", detail={"hint": "高德 POI 检索未返回结果，请检查城市名或 API 配额"})

    user_prompt = (
        f"为【{state['city']}】规划{state['travel_days']}天行程（{state['start_date']}至{state['end_date']}），"
        f"交通:{state['transportation']}，住宿:{state['accommodation']}，"
        f"偏好:{'、'.join(state.get('preferences') or []) or '均衡'}，要求:{state.get('free_text_input') or '无'}。\n"
        f"{_format_candidates(state)}\n"
        f"输出恰好{state['travel_days']}天，day_index从0到{state['travel_days'] - 1}。"
    )
    attempts = state.get("llm_attempts", 0) + 1
    try:
        result: _LLMPlan | None = await get_structured_model(_LLMPlan, temperature=0.4).ainvoke(
            [SystemMessage(content=_PLANNER_SYSTEM_PROMPT), HumanMessage(content=user_prompt)]
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("llm_generate_failed", extra={"error": str(exc)})
        raise PlanGenerationError("大模型生成行程暂时失败，请稍后重试", detail={"attempt": attempts}, internal_detail={"error": str(exc)}) from exc

    if not isinstance(result, _LLMPlan) or not result.days:
        raise PlanGenerationError("未能生成有效的行程编排结果，请稍后重试", detail={"attempt": attempts})
    return {"plan": _merge_plan(state, result), "llm_attempts": attempts}


def _match_poi(name: str, index: dict[str, POIInfo]) -> POIInfo | None:
    if poi := index.get(name):
        return poi
    return next((c for k, c in index.items() if name in k or k in name), None)


def _merge_plan(state: TripPlannerState, llm_plan: _LLMPlan | None) -> TripPlan:
    if llm_plan is None or not getattr(llm_plan, "days", None):
        raise PlanGenerationError("未能生成有效的行程编排结果，请稍后重试")

    attr_idx = {p.name: p for p in (state.get("attractions") or [])}
    hotel_idx = {p.name: p for p in (state.get("hotels") or [])}
    weather_idx = {w.date: w for w in (state.get("weather") or [])}
    date_list = state.get("date_list") or []
    used: set[str] = set()
    days: list[DayPlan] = []

    for idx, d in enumerate(llm_plan.days):
        date_str = date_list[idx] if idx < len(date_list) else (date_list[-1] if date_list else state["start_date"])
        attractions: list[Attraction] = []
        for pick in d.attractions:
            poi = _match_poi(pick.name, attr_idx)
            if poi is None or poi.name in used:
                continue
            used.add(poi.name)
            attractions.append(
                Attraction(
                    name=poi.name, address=poi.address, location=poi.location,
                    visit_duration=max(10, min(pick.visit_duration or 120, 600)),
                    description=pick.description or poi.type, category=_first_type(poi.type),
                    rating=poi.rating, photos=poi.photos, poi_id=poi.id,
                    image_url=poi.photos[0] if poi.photos else None, ticket_price=max(0, pick.ticket_price or 0),
                )
            )

        hotel = None
        if d.hotel_name and (hp := _match_poi(d.hotel_name, hotel_idx)):
            hotel = Hotel(
                name=hp.name, address=hp.address, location=hp.location,
                price_range=f"约 {hp.cost:.0f} 元/晚" if hp.cost else "",
                rating=f"{hp.rating:.1f}" if hp.rating else "",
                type=_first_type(hp.type) or "酒店",
                estimated_cost=int(hp.cost) if hp.cost else 0, tel=hp.tel, poi_id=hp.id,
            )

        days.append(
            DayPlan(
                date=date_str, day_index=idx, description=d.description,
                transportation=d.transportation or state["transportation"],
                accommodation=d.accommodation or state["accommodation"],
                hotel=hotel, attractions=attractions,
                meals=[Meal(type=_normalize_meal_type(m.type), name=m.name, description=m.description or None, estimated_cost=max(0, m.estimated_cost or 0)) for m in d.meals],
                tips=d.tips,
            )
        )

    while len(days) < len(date_list):
        i = len(days)
        days.append(DayPlan(date=date_list[i], day_index=i, description=f"第 {i + 1} 天：自由活动", transportation=state["transportation"], accommodation=state["accommodation"]))

    weather_info = [weather_idx[d] for d in date_list if d in weather_idx]
    budget = None
    if (b := llm_plan.budget) is not None:
        ta, th, tm, tt = max(0, b.total_attractions), max(0, b.total_hotels), max(0, b.total_meals), max(0, b.total_transportation)
        budget = Budget(total_attractions=ta, total_hotels=th, total_meals=tm, total_transportation=tt, total=ta + th + tm + tt)

    return TripPlan(
        city=state["city"], start_date=state["start_date"], end_date=state["end_date"],
        days=days, weather_info=weather_info, overall_suggestions=llm_plan.overall_suggestions, budget=budget,
        meta={
            "engine": "langgraph",
            "attractions_available": len(state.get("attractions") or []),
            "hotels_available": len(state.get("hotels") or []),
            "weather_days": len(weather_info),
            "request_id": state.get("request_id"),
        },
    )


def _first_type(raw: str) -> str:
    parts = [p.strip() for p in (raw or "").split(";") if p.strip()]
    return parts[-1] if parts else ""


def _normalize_meal_type(raw: str) -> str:
    return {"早餐": "breakfast", "午餐": "lunch", "晚餐": "dinner", "加餐": "snack", "breakfast": "breakfast", "lunch": "lunch", "dinner": "dinner", "snack": "snack"}.get((raw or "").strip().lower(), "lunch")


async def validate_plan_node(state: TripPlannerState) -> dict[str, Any]:
    plan = state.get("plan")
    if plan is None:
        return {"validation_errors": ["行程生成失败，未产生计划"]}
    errors: list[str] = []
    warnings: list[str] = []
    if len(plan.days) != state["travel_days"]:
        errors.append(f"行程天数不符：期望 {state['travel_days']} 天，实际 {len(plan.days)} 天")
    for day in plan.days:
        if not day.attractions:
            warnings.append(f"{day.date} 没有安排景点")
        elif len(day.attractions) > 4:
            warnings.append(f"{day.date} 安排了 {len(day.attractions)} 个景点，可能过于紧凑")
        if missing := ({"breakfast", "lunch", "dinner"} - {m.type for m in day.meals}):
            warnings.append(f"{day.date} 缺少餐食安排：{'、'.join(sorted(missing))}")
    if not plan.weather_info and not any("天气" in w for w in (state.get("warnings") or [])):
        warnings.append("未获取到天气信息，行程未考虑天气因素")
    if sum(len(d.attractions) for d in plan.days) == 0:
        errors.append("行程中没有任何景点")
    return {"validation_errors": errors, "warnings": warnings}


async def fail_node(state: TripPlannerState) -> dict[str, Any]:
    errors = state.get("validation_errors") or []
    raise PlanGenerationError(
        "；".join(errors) if errors else "行程生成失败",
        detail={"request_id": state.get("request_id"), "warnings": state.get("warnings") or []},
    )


def route_after_validation(state: TripPlannerState) -> str:
    return "fail" if state.get("validation_errors") else "end"
