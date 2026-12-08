"""LangGraph 工作流节点实现。

核心设计原则：**LLM 负责编排与文案，真实数据由高德提供。**
LLM 只被要求做"从候选景点中挑选 + 安排日程 + 写描述"，
坐标、地址、评分等事实性字段一律从高德 POI 结果回填，
避免原实现中 LLM 编造经纬度（原代码 fallback 甚至硬编码北京坐标）。
"""

from __future__ import annotations

import asyncio
import math
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from ..core.errors import InvalidCityError, PlanGenerationError, UpstreamError
from ..core.logging import get_logger
from ..models.schemas import (
    Attraction,
    Budget,
    DayPlan,
    Hotel,
    Meal,
    POIInfo,
    TripPlan,
    WeatherInfo,
)
from ..services.amap_service import get_amap_client
from ..services.llm_service import get_structured_model
from .state import TripPlannerState

logger = get_logger(__name__)


# ======================================================================
# 偏好 → 检索词
# ======================================================================
# 直接把用户偏好（如「美食」）当关键词丢给高德 POI 检索会得到错误结果：
# 高德在 keywords 为「美食」时会忽略 types=110000 的类型过滤，返回火锅店、
# 夜市等餐饮 POI（实测 type 字段却是「风景名胜;风景名胜相关;旅游景点」），
# 于是行程里出现「XX 火锅店」被当成景点。这里把偏好翻译成真正能搜到
# 景点的关键词。
PREFERENCE_KEYWORDS: dict[str, list[str]] = {
    "历史文化": ["博物馆", "古迹"],
    "自然风光": ["公园", "风景名胜"],
    "美食": ["美食街", "小吃街"],
    "购物": ["商业街", "购物中心"],
    "艺术": ["美术馆", "艺术馆"],
    "休闲": ["古镇", "茶馆"],
}

#: 单次行程最多并发检索多少个关键词。每个关键词一次高德请求，
#: 3 个偏好 × 2 = 6 次并发会顶到个人 key 的 QPS 上限（实测触发
#: ``CUQPS_HAS_EXCEEDED_THE_LIMIT``），因此设上限并从各偏好轮流取。
MAX_KEYWORDS = 4

#: 候选景点距市中心的最大直线距离（公里）。超出范围的 POI 多为
#: 行政上隶属本市、实际在远郊或邻近县市的景点（实测成都中心到
#: 「灌县古城」63 公里，属于都江堰），不适合塞进市区行程。
MAX_ATTRACTION_DISTANCE_KM = 40.0


def _haversine_km(
    lon1: float, lat1: float, lon2: float, lat2: float
) -> float:
    """两点间球面距离（公里）。"""
    radius = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = math.radians(lon2 - lon1)
    h = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * radius * math.asin(math.sqrt(h))


def _preference_keywords(preferences: list[str]) -> list[str]:
    """把用户偏好翻译成高德景点检索关键词。

    多偏好时不是简单拼接——每个偏好最多取 1 个关键词、轮流取，
    避免"第一个偏好占满全部名额"或"关键词太多顶爆 QPS 上限"。
    """
    buckets: list[list[str]] = []
    for pref in preferences:
        mapped = PREFERENCE_KEYWORDS.get(pref)
        if mapped:
            buckets.append(list(mapped))
        else:
            # 用户自由输入的偏好直接当关键词用
            buckets.append([pref])

    # 轮流从各偏好取关键词：第一轮各取第一个，第二轮各取第二个……
    keywords: list[str] = []
    round_index = 0
    while len(keywords) < MAX_KEYWORDS and any(
        round_index < len(b) for b in buckets
    ):
        for bucket in buckets:
            if round_index < len(bucket) and len(keywords) < MAX_KEYWORDS:
                keywords.append(bucket[round_index])
        round_index += 1

    # 去重但保持顺序
    seen: set[str] = set()
    unique = [k for k in keywords if not (k in seen or seen.add(k))]
    return unique or ["景点"]


# ======================================================================
# LLM 输出契约
# ======================================================================
class _LLMAttractionPick(BaseModel):
    """LLM 从候选景点中挑选的结果。"""

    name: str = Field(description="景点名称，必须从候选列表中选取")
    visit_duration: int = Field(default=120, description="建议游览分钟数")
    description: str = Field(default="", description="一句话亮点描述")
    ticket_price: int = Field(default=0, description="门票价格（元），未知填 0")


class _LLMMeal(BaseModel):
    """LLM 推荐的餐饮。"""

    type: str = Field(description="breakfast / lunch / dinner")
    name: str = Field(description="餐厅或菜品名称")
    description: str = Field(default="", description="简短推荐理由")
    estimated_cost: int = Field(default=0, description="人均预估费用（元）")


class _LLMDay(BaseModel):
    """LLM 生成的单日行程。"""

    day_index: int = Field(description="第几天，从 0 开始")
    description: str = Field(description="当日行程概述")
    transportation: str = Field(default="公共交通", description="当日主要交通方式")
    accommodation: str = Field(default="", description="住宿安排")
    hotel_name: str = Field(default="", description="推荐酒店名称，从候选酒店中选取")
    attractions: list[_LLMAttractionPick] = Field(description="当天景点，2-3 个")
    meals: list[_LLMMeal] = Field(default_factory=list, description="当天三餐")
    tips: list[str] = Field(default_factory=list, description="当日实用提示")


class _LLMBudget(BaseModel):
    """LLM 估算的预算。"""

    total_attractions: int = Field(default=0)
    total_hotels: int = Field(default=0)
    total_meals: int = Field(default=0)
    total_transportation: int = Field(default=0)


class _LLMPlan(BaseModel):
    """LLM 生成的完整行程骨架。"""

    days: list[_LLMDay] = Field(description="逐日行程")
    overall_suggestions: str = Field(default="", description="总体建议")
    budget: _LLMBudget | None = Field(default=None, description="预算估算")


# ======================================================================
# 提示词
# ======================================================================
_PLANNER_SYSTEM_PROMPT = """你是一位资深旅行规划师，擅长为游客设计节奏合理、体验丰富的行程。

工作规则：
1. 你只能从用户提供的【候选景点】和【候选酒店】中选择，**不得虚构任何名称**。
2. 每天安排 2-3 个景点，地理位置尽量相邻，避免来回折返。
3. 每天必须包含早餐、午餐、晚餐三条推荐。
4. 参考提供的天气信息，雨天优先安排室内景点，高温天避免正午户外长时间活动。
5. 结合用户偏好标签排序候选景点。
6. 预算按人民币估算，门票价格未知填 0。
7. 用中文输出，语言自然、具体、有画面感，避免空话套话。

请严格按结构化格式输出。"""


def _format_candidates(state: TripPlannerState) -> str:
    """把候选景点/酒店格式化为紧凑文本，控制 token 消耗。"""
    lines: list[str] = []

    lines.append("【候选景点】")
    for idx, poi in enumerate(state.get("attractions") or [], start=1):
        rating = f"{poi.rating:.1f}" if poi.rating else "-"
        lines.append(
            f"{idx}. {poi.name} | 地址: {poi.address or '未知'} | 评分: {rating} | 类型: {poi.type}"
        )

    lines.append("")
    lines.append("【候选酒店】")
    for idx, poi in enumerate(state.get("hotels") or [], start=1):
        rating = f"{poi.rating:.1f}" if poi.rating else "-"
        cost = f"{poi.cost:.0f}元" if poi.cost else "价格未知"
        lines.append(
            f"{idx}. {poi.name} | 地址: {poi.address or '未知'} | 评分: {rating} | {cost}"
        )

    weather = state.get("weather") or []
    if weather:
        lines.append("")
        lines.append("【天气预报】")
        for w in weather:
            lines.append(
                f"{w.date}: 白天{w.day_weather} {w.day_temp}°C，夜间{w.night_weather} "
                f"{w.night_temp}°C，{w.wind_direction}{w.wind_power}"
            )

    return "\n".join(lines)


# ======================================================================
# 节点：解析城市
# ======================================================================
async def resolve_city_node(state: TripPlannerState) -> dict[str, Any]:
    """把城市名解析为 adcode / citycode / 中心坐标。"""
    city = state["city"]
    logger.info("node_resolve_city", extra={"city": city, "request_id": state.get("request_id")})

    client = get_amap_client()
    try:
        adcode, citycode, center = await client.resolve_city(city)
    except InvalidCityError:
        # 城市无效属于客户端输入错误，直接快速失败返回 422，不再浪费后续高德与 LLM 配额
        raise
    except UpstreamError as exc:
        logger.error("resolve_city_failed", extra={"city": city, "error": exc.message})
        return {
            "adcode": "",
            "citycode": "",
            "city_center": None,
            "warnings": [f"无法解析城市「{city}」的行政区划：{exc.message}"],
        }

    return {
        "adcode": adcode,
        "citycode": citycode,
        "city_center": (
            {"longitude": center.longitude, "latitude": center.latitude}
            if center
            else None
        ),
    }


# ======================================================================
# 节点：检索景点 / 酒店 / 天气（三个并行）
# ======================================================================
async def fetch_attractions_node(state: TripPlannerState) -> dict[str, Any]:
    """检索候选景点。

    原实现只取 ``preferences[0]`` 一个偏好，用户多选时其余偏好被静默丢弃。
    这里对每个偏好并发检索并按 POI ID 去重合并，真正用上全部偏好。

    另外做两件必要的数据清洗（原实现都没有，导致行程里出现火锅店
    和远郊景点）：
    1. 偏好先翻译成能搜到景点的关键词（见 ``PREFERENCE_KEYWORDS``）；
    2. 过滤掉离市中心过远的 POI（见 ``MAX_ATTRACTION_DISTANCE_KM``）。
    """
    city = state["city"]
    preferences = [p for p in (state.get("preferences") or []) if p]
    keywords = _preference_keywords(preferences)

    logger.info(
        "node_fetch_attractions",
        extra={
            "city": city,
            "preferences": preferences,
            "keywords": keywords,
            "request_id": state.get("request_id"),
        },
    )

    client = get_amap_client()
    warnings: list[str] = []

    # 并发检索，避免多偏好时串行累加延迟
    results = await asyncio.gather(
        *(client.search_attractions(city, kw, limit=10) for kw in keywords),
        return_exceptions=True,
    )

    merged: list[POIInfo] = []
    seen: set[str] = set()
    for kw, result in zip(keywords, results):
        if isinstance(result, BaseException):
            message = getattr(result, "message", None) or str(result)
            logger.warning("fetch_attractions_failed", extra={"keyword": kw, "error": message})
            warnings.append(f"景点检索失败（{kw}）：{message}")
            continue
        for poi in result:
            key = poi.id or poi.name
            if key in seen:
                continue
            seen.add(key)
            merged.append(poi)

    if not merged:
        warnings.append("未检索到景点数据")
        return {"attractions": [], "warnings": warnings}

    # 过滤远郊景点：行政上属于本市但实际在几十公里外的，不适合市区行程
    center = state.get("city_center") or {}
    center_lon = center.get("longitude")
    center_lat = center.get("latitude")

    if center_lon is not None and center_lat is not None:
        in_range: list[POIInfo] = []
        dropped = 0
        for poi in merged:
            distance = _haversine_km(
                center_lon,
                center_lat,
                poi.location.longitude,
                poi.location.latitude,
            )
            if distance <= MAX_ATTRACTION_DISTANCE_KM:
                in_range.append(poi)
            else:
                dropped += 1

        if dropped and not in_range:
            # 全部超距时保留原结果，总比没有强
            warnings.append(
                f"检索到的景点均距市中心超过 {MAX_ATTRACTION_DISTANCE_KM:.0f} 公里"
            )
        elif dropped:
            logger.info(
                "attractions_distance_filtered",
                extra={"dropped": dropped, "kept": len(in_range)},
            )
            merged = in_range

    return {"attractions": merged[:15], "warnings": warnings}


async def fetch_hotels_node(state: TripPlannerState) -> dict[str, Any]:
    """检索候选酒店。"""
    city = state["city"]
    logger.info(
        "node_fetch_hotels", extra={"city": city, "request_id": state.get("request_id")}
    )

    client = get_amap_client()
    try:
        pois = await client.search_hotels(city, limit=8)
    except UpstreamError as exc:
        logger.warning("fetch_hotels_failed", extra={"error": exc.message})
        return {"hotels": [], "warnings": [f"酒店检索失败：{exc.message}"]}

    return {"hotels": pois}


async def fetch_weather_node(state: TripPlannerState) -> dict[str, Any]:
    """检索天气预报。

    高德天气接口只能提供未来约 4 天的预报，因此这里**按行程日期裁剪**：
    - 有交集：只保留落在行程内的日期，避免把"今天的天气"塞进一个月后的行程。
    - 无交集：返回空列表并明确告知用户原因，而不是让 LLM 凭空编造天气。
    """
    city = state["city"]
    date_list = state.get("date_list") or []
    logger.info(
        "node_fetch_weather", extra={"city": city, "request_id": state.get("request_id")}
    )

    client = get_amap_client()
    try:
        weather = await client.get_weather(city)
    except UpstreamError as exc:
        logger.warning("fetch_weather_failed", extra={"error": exc.message})
        return {"weather": [], "warnings": [f"天气查询失败：{exc.message}"]}

    if not weather:
        return {"weather": [], "warnings": ["未获取到天气预报"]}

    in_range = [w for w in weather if w.date in date_list]
    if not in_range:
        return {
            "weather": [],
            "warnings": [
                f"行程日期（{state.get('start_date')} 起）超出高德天气预报范围"
                f"（{weather[0].date} ~ {weather[-1].date}），行程未参考天气因素"
            ],
        }

    return {"weather": in_range}


# ======================================================================
# 节点：调用 LLM 生成行程
# ======================================================================
async def generate_plan_node(state: TripPlannerState) -> dict[str, Any]:
    """调用 LLM 生成行程骨架。"""
    logger.info(
        "node_generate_plan",
        extra={
            "city": state["city"],
            "days": state["travel_days"],
            "attractions": len(state.get("attractions") or []),
            "request_id": state.get("request_id"),
        },
    )

    if not state.get("attractions"):
        raise PlanGenerationError(
            "没有可用的景点数据，无法生成行程",
            detail={"hint": "高德 POI 检索未返回结果，请检查城市名或 API 配额"},
        )

    user_prompt = "\n".join(
        [
            f"请为【{state['city']}】设计 {state['travel_days']} 天行程。",
            f"日期：{state['start_date']} 至 {state['end_date']}",
            f"交通方式：{state['transportation']}",
            f"住宿偏好：{state['accommodation']}",
            f"用户偏好：{'、'.join(state.get('preferences') or []) or '无特别偏好'}",
            f"额外要求：{state.get('free_text_input') or '无'}",
            "",
            _format_candidates(state),
            "",
            f"请生成恰好 {state['travel_days']} 天的行程，day_index 从 0 到 {state['travel_days'] - 1}。",
        ]
    )

    model = get_structured_model(_LLMPlan, temperature=0.4)

    attempts = state.get("llm_attempts", 0) + 1
    try:
        result: _LLMPlan | None = await model.ainvoke(
            [
                SystemMessage(content=_PLANNER_SYSTEM_PROMPT),
                HumanMessage(content=user_prompt),
            ]
        )
    except Exception as exc:  # noqa: BLE001 - LLM 供应商异常类型多样
        logger.error("llm_generate_failed", extra={"error": str(exc)})
        raise PlanGenerationError(
            "大模型生成行程暂时失败，请稍后重试",
            detail={"attempt": attempts},
            internal_detail={"error": str(exc)},
        ) from exc

    if result is None or not isinstance(result, _LLMPlan) or not result.days:
        logger.error(
            "llm_generate_empty_result",
            extra={"attempt": attempts, "result_type": type(result).__name__},
        )
        raise PlanGenerationError(
            "未能生成有效的行程编排结果，请稍后重试",
            detail={"attempt": attempts},
        )

    plan = _merge_plan(state, result)
    return {"plan": plan, "llm_attempts": attempts}


def _merge_plan(state: TripPlannerState, llm_plan: _LLMPlan | None) -> TripPlan:
    """把 LLM 的编排结果与高德真实数据合并成最终 TripPlan。"""
    if llm_plan is None or not getattr(llm_plan, "days", None):
        raise PlanGenerationError("未能生成有效的行程编排结果，请稍后重试")
    attraction_index: dict[str, Any] = {
        poi.name: poi for poi in (state.get("attractions") or [])
    }
    hotel_index: dict[str, Any] = {poi.name: poi for poi in (state.get("hotels") or [])}
    weather_by_date: dict[str, WeatherInfo] = {
        w.date: w for w in (state.get("weather") or [])
    }
    date_list = state.get("date_list") or []

    days: list[DayPlan] = []
    used_attractions: set[str] = set()

    for idx, llm_day in enumerate(llm_plan.days):
        date_str = (
            date_list[idx]
            if idx < len(date_list)
            else (date_list[-1] if date_list else state["start_date"])
        )

        attractions: list[Attraction] = []
        for pick in llm_day.attractions:
            poi = attraction_index.get(pick.name)
            if poi is None:
                # 容忍 LLM 轻微改写名称：做子串匹配
                for name, candidate in attraction_index.items():
                    if pick.name in name or name in pick.name:
                        poi = candidate
                        break
            if poi is None:
                logger.debug("llm_picked_unknown_attraction", extra={"name": pick.name})
                continue
            if poi.name in used_attractions:
                continue
            used_attractions.add(poi.name)

            attractions.append(
                Attraction(
                    name=poi.name,
                    address=poi.address,
                    location=poi.location,
                    visit_duration=max(10, min(pick.visit_duration or 120, 600)),
                    description=pick.description or poi.type,
                    category=_first_type(poi.type),
                    rating=poi.rating,
                    photos=poi.photos,
                    poi_id=poi.id,
                    image_url=poi.photos[0] if poi.photos else None,
                    ticket_price=max(0, pick.ticket_price or 0),
                )
            )

        hotel: Hotel | None = None
        if llm_day.hotel_name:
            hotel_poi = hotel_index.get(llm_day.hotel_name)
            if hotel_poi is None:
                for name, candidate in hotel_index.items():
                    if llm_day.hotel_name in name or name in llm_day.hotel_name:
                        hotel_poi = candidate
                        break
            if hotel_poi is not None:
                hotel = Hotel(
                    name=hotel_poi.name,
                    address=hotel_poi.address,
                    location=hotel_poi.location,
                    price_range=(
                        f"约 {hotel_poi.cost:.0f} 元/晚" if hotel_poi.cost else ""
                    ),
                    rating=f"{hotel_poi.rating:.1f}" if hotel_poi.rating else "",
                    type=_first_type(hotel_poi.type) or "酒店",
                    estimated_cost=int(hotel_poi.cost) if hotel_poi.cost else 0,
                    tel=hotel_poi.tel,
                    poi_id=hotel_poi.id,
                )

        meals = [
            Meal(
                type=_normalize_meal_type(m.type),
                name=m.name,
                description=m.description or None,
                estimated_cost=max(0, m.estimated_cost or 0),
            )
            for m in llm_day.meals
        ]

        days.append(
            DayPlan(
                date=date_str,
                day_index=idx,
                description=llm_day.description,
                transportation=llm_day.transportation or state["transportation"],
                accommodation=llm_day.accommodation or state["accommodation"],
                hotel=hotel,
                attractions=attractions,
                meals=meals,
                tips=llm_day.tips,
            )
        )

    # 补齐天数（LLM 少返回时用空日程占位，而不是静默少几天）
    while len(days) < len(date_list):
        idx = len(days)
        days.append(
            DayPlan(
                date=date_list[idx],
                day_index=idx,
                description=f"第 {idx + 1} 天：自由活动",
                transportation=state["transportation"],
                accommodation=state["accommodation"],
            )
        )

    weather_info = [
        weather_by_date[d] for d in date_list if d in weather_by_date
    ]

    budget = None
    if llm_plan.budget is not None:
        b = llm_plan.budget
        total = (
            b.total_attractions
            + b.total_hotels
            + b.total_meals
            + b.total_transportation
        )
        budget = Budget(
            total_attractions=max(0, b.total_attractions),
            total_hotels=max(0, b.total_hotels),
            total_meals=max(0, b.total_meals),
            total_transportation=max(0, b.total_transportation),
            total=max(0, total),
        )

    return TripPlan(
        city=state["city"],
        start_date=state["start_date"],
        end_date=state["end_date"],
        days=days,
        weather_info=weather_info,
        overall_suggestions=llm_plan.overall_suggestions,
        budget=budget,
        meta={
            "engine": "langgraph",
            "attractions_available": len(state.get("attractions") or []),
            "hotels_available": len(state.get("hotels") or []),
            "weather_days": len(weather_info),
            "request_id": state.get("request_id"),
        },
    )


def _first_type(raw: str) -> str:
    """从高德 ``"风景名胜;风景名胜;国家级景点"`` 中取最细粒度类别。"""
    if not raw:
        return ""
    parts = [p for p in raw.split(";") if p.strip()]
    return parts[-1].strip() if parts else ""


def _normalize_meal_type(raw: str) -> str:
    """把 LLM 可能返回的中文餐型归一化。"""
    mapping = {
        "早餐": "breakfast",
        "午餐": "lunch",
        "晚餐": "dinner",
        "加餐": "snack",
        "breakfast": "breakfast",
        "lunch": "lunch",
        "dinner": "dinner",
        "snack": "snack",
    }
    return mapping.get((raw or "").strip().lower(), "lunch")


# ======================================================================
# 节点：校验
# ======================================================================
async def validate_plan_node(state: TripPlannerState) -> dict[str, Any]:
    """校验生成的计划是否满足业务约束。"""
    plan = state.get("plan")
    errors: list[str] = []
    warnings: list[str] = []

    if plan is None:
        return {"validation_errors": ["行程生成失败，未产生计划"]}

    if len(plan.days) != state["travel_days"]:
        errors.append(
            f"行程天数不符：期望 {state['travel_days']} 天，实际 {len(plan.days)} 天"
        )

    for day in plan.days:
        if not day.attractions:
            warnings.append(f"{day.date} 没有安排景点")
        if len(day.attractions) > 4:
            warnings.append(f"{day.date} 安排了 {len(day.attractions)} 个景点，可能过于紧凑")
        meal_types = {m.type for m in day.meals}
        missing = {"breakfast", "lunch", "dinner"} - meal_types
        if missing:
            warnings.append(f"{day.date} 缺少餐食安排：{'、'.join(sorted(missing))}")

    if not plan.weather_info:
        # 上游 fetch_weather 已给出具体原因（如超出预报范围）时不再重复提示
        upstream = state.get("warnings") or []
        if not any("天气" in w for w in upstream):
            warnings.append("未获取到天气信息，行程未考虑天气因素")

    total_attractions = sum(len(d.attractions) for d in plan.days)
    if total_attractions == 0:
        errors.append("行程中没有任何景点")

    logger.info(
        "node_validate",
        extra={
            "errors": len(errors),
            "warnings": len(warnings),
            "request_id": state.get("request_id"),
        },
    )

    return {"validation_errors": errors, "warnings": warnings}


# ======================================================================
# 节点：失败兜底（显式报错，不再伪造数据）
# ======================================================================
async def fail_node(state: TripPlannerState) -> dict[str, Any]:
    """汇总失败原因并抛出异常。

    旧实现在这里返回硬编码的假数据（"XX景点1"、北京坐标），
    属于最危险的"静默错误"。新实现显式失败，让调用方知道真实原因。
    """
    errors = state.get("validation_errors") or []
    message = "；".join(errors) if errors else "行程生成失败"
    raise PlanGenerationError(
        message,
        detail={
            "request_id": state.get("request_id"),
            "warnings": state.get("warnings") or [],
        },
    )


def route_after_validation(state: TripPlannerState) -> str:
    """条件边：校验通过则结束，否则进入失败节点。"""
    if state.get("validation_errors"):
        return "fail"
    return "end"
