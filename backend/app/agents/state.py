"""LangGraph 工作流的状态定义。

State 采用 ``TypedDict``：
- 普通字段是"覆盖"语义（后写入者胜出）。
- 带 ``Annotated[..., operator.add]`` 的字段是"追加"语义，
  用于并行节点同时写入时安全合并（LangGraph 的 reducer 机制）。
"""

from __future__ import annotations

import operator
from datetime import date, timedelta
from typing import Annotated, TypedDict

from ..models.schemas import POIInfo, TripPlan, WeatherInfo


class TripPlannerState(TypedDict, total=False):
    """行程规划工作流的共享状态。"""

    # ---- 输入（由 API 层写入）----
    city: str
    start_date: str
    end_date: str
    transportation: str
    accommodation: str
    preferences: list[str]
    free_text_input: str
    travel_days: int
    date_list: list[str]

    # ---- 城市解析结果 ----
    adcode: str
    citycode: str
    city_center: dict[str, float] | None

    # ---- 并行检索结果 ----
    attractions: list[POIInfo]
    hotels: list[POIInfo]
    weather: list[WeatherInfo]

    # ---- LLM 生成 ----
    plan: TripPlan | None
    llm_attempts: int

    # ---- 校验与诊断（并行节点追加写入）----
    validation_errors: Annotated[list[str], operator.add]
    warnings: Annotated[list[str], operator.add]

    # ---- 元数据 ----
    request_id: str


def build_initial_state(
    *,
    city: str,
    start_date: date,
    end_date: date,
    transportation: str,
    accommodation: str,
    preferences: list[str],
    free_text_input: str,
    request_id: str,
) -> TripPlannerState:
    """从 API 请求构造初始状态。"""
    days = (end_date - start_date).days + 1
    date_list = [(start_date + timedelta(days=i)).isoformat() for i in range(days)]
    return TripPlannerState(
        city=city,
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
        transportation=transportation,
        accommodation=accommodation,
        preferences=preferences,
        free_text_input=free_text_input,
        travel_days=days,
        date_list=date_list,
        adcode="",
        citycode="",
        city_center=None,
        attractions=[],
        hotels=[],
        weather=[],
        plan=None,
        llm_attempts=0,
        validation_errors=[],
        warnings=[],
        request_id=request_id,
    )


__all__ = ["TripPlannerState", "build_initial_state"]
