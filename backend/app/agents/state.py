"""LangGraph 工作流共享状态定义。"""

from __future__ import annotations

import operator
from datetime import date, timedelta
from typing import Annotated, TypedDict

from ..models.schemas import POIInfo, TripPlan, WeatherInfo


class TripPlannerState(TypedDict, total=False):
    city: str
    start_date: str
    end_date: str
    transportation: str
    accommodation: str
    preferences: list[str]
    free_text_input: str
    travel_days: int
    date_list: list[str]
    adcode: str
    citycode: str
    city_center: dict[str, float] | None
    attractions: list[POIInfo]
    hotels: list[POIInfo]
    weather: list[WeatherInfo]
    plan: TripPlan | None
    llm_attempts: int
    validation_errors: Annotated[list[str], operator.add]
    warnings: Annotated[list[str], operator.add]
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
    days = (end_date - start_date).days + 1
    return TripPlannerState(
        city=city,
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
        transportation=transportation,
        accommodation=accommodation,
        preferences=preferences,
        free_text_input=free_text_input,
        travel_days=days,
        date_list=[(start_date + timedelta(days=i)).isoformat() for i in range(days)],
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
