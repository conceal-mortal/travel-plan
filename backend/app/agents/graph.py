"""LangGraph 工作流：resolve_city -> 并行检索(景点/酒店/天气) -> generate_plan -> validate -> fail/END。"""

from __future__ import annotations

from functools import lru_cache

from langgraph.graph import END, START, StateGraph

from .nodes import (
    fail_node,
    fetch_attractions_node,
    fetch_hotels_node,
    fetch_weather_node,
    generate_plan_node,
    resolve_city_node,
    route_after_validation,
    validate_plan_node,
)
from .state import TripPlannerState

NODE_RESOLVE_CITY = "resolve_city"
NODE_FETCH_ATTRACTIONS = "fetch_attractions"
NODE_FETCH_HOTELS = "fetch_hotels"
NODE_FETCH_WEATHER = "fetch_weather"
NODE_GENERATE_PLAN = "generate_plan"
NODE_VALIDATE = "validate"
NODE_FAIL = "fail"


def build_graph() -> StateGraph:
    g = StateGraph(TripPlannerState)
    for name, fn in (
        (NODE_RESOLVE_CITY, resolve_city_node),
        (NODE_FETCH_ATTRACTIONS, fetch_attractions_node),
        (NODE_FETCH_HOTELS, fetch_hotels_node),
        (NODE_FETCH_WEATHER, fetch_weather_node),
        (NODE_GENERATE_PLAN, generate_plan_node),
        (NODE_VALIDATE, validate_plan_node),
        (NODE_FAIL, fail_node),
    ):
        g.add_node(name, fn)

    g.add_edge(START, NODE_RESOLVE_CITY)
    for node in (NODE_FETCH_ATTRACTIONS, NODE_FETCH_HOTELS, NODE_FETCH_WEATHER):
        g.add_edge(NODE_RESOLVE_CITY, node)
        g.add_edge(node, NODE_GENERATE_PLAN)
    g.add_edge(NODE_GENERATE_PLAN, NODE_VALIDATE)
    g.add_conditional_edges(NODE_VALIDATE, route_after_validation, {"fail": NODE_FAIL, "end": END})
    g.add_edge(NODE_FAIL, END)
    return g


@lru_cache(maxsize=1)
def get_compiled_graph():
    return build_graph().compile(name="trip_planner")


def reset_graph_cache() -> None:
    get_compiled_graph.cache_clear()
