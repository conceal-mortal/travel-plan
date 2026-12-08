"""LangGraph 工作流定义：多源并行检索 → LLM 编排 → 校验。

图结构::

    START
      │
    resolve_city
      ├──────────┬──────────┐
      ▼          ▼          ▼
  attractions  hotels    weather      ← 同一 superstep 并行执行
      └──────────┴──────────┘
                 ▼
           generate_plan            ← LLM 结构化输出
                 ▼
             validate
                 ├── errors? ──▶ fail ──▶ END
                 └── ok ──────▶ END

并行 fan-out 相比原实现的 4 次串行 LLM 调用，把外部 I/O 等待时间叠加
改为并发，是端到端耗时下降的主要来源。
"""

from __future__ import annotations

from functools import lru_cache

from langgraph.graph import END, START, StateGraph

from ..core.logging import get_logger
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

logger = get_logger(__name__)

# 节点名常量，避免字符串散落
NODE_RESOLVE_CITY = "resolve_city"
NODE_FETCH_ATTRACTIONS = "fetch_attractions"
NODE_FETCH_HOTELS = "fetch_hotels"
NODE_FETCH_WEATHER = "fetch_weather"
NODE_GENERATE_PLAN = "generate_plan"
NODE_VALIDATE = "validate"
NODE_FAIL = "fail"


def build_graph() -> StateGraph:
    """构造未编译的 StateGraph。"""
    graph = StateGraph(TripPlannerState)

    graph.add_node(NODE_RESOLVE_CITY, resolve_city_node)
    graph.add_node(NODE_FETCH_ATTRACTIONS, fetch_attractions_node)
    graph.add_node(NODE_FETCH_HOTELS, fetch_hotels_node)
    graph.add_node(NODE_FETCH_WEATHER, fetch_weather_node)
    graph.add_node(NODE_GENERATE_PLAN, generate_plan_node)
    graph.add_node(NODE_VALIDATE, validate_plan_node)
    graph.add_node(NODE_FAIL, fail_node)

    graph.add_edge(START, NODE_RESOLVE_CITY)

    # 三路并行 fan-out（同一 superstep）
    graph.add_edge(NODE_RESOLVE_CITY, NODE_FETCH_ATTRACTIONS)
    graph.add_edge(NODE_RESOLVE_CITY, NODE_FETCH_HOTELS)
    graph.add_edge(NODE_RESOLVE_CITY, NODE_FETCH_WEATHER)

    # 汇聚：三个节点全部完成后才进入 generate_plan
    graph.add_edge(NODE_FETCH_ATTRACTIONS, NODE_GENERATE_PLAN)
    graph.add_edge(NODE_FETCH_HOTELS, NODE_GENERATE_PLAN)
    graph.add_edge(NODE_FETCH_WEATHER, NODE_GENERATE_PLAN)

    graph.add_edge(NODE_GENERATE_PLAN, NODE_VALIDATE)

    graph.add_conditional_edges(
        NODE_VALIDATE,
        route_after_validation,
        {"fail": NODE_FAIL, "end": END},
    )
    graph.add_edge(NODE_FAIL, END)

    return graph


@lru_cache(maxsize=1)
def get_compiled_graph():
    """获取编译后的工作流（进程内单例）。

    不挂 checkpointer：行程生成是单次请求-响应语义，无需跨轮状态。
    如需人工介入（human-in-the-loop）或断点续跑，再挂 InMemorySaver / PostgresSaver。
    """
    compiled = build_graph().compile(name="trip_planner")
    logger.info("graph_compiled", extra={"nodes": 7})
    return compiled


def reset_graph_cache() -> None:
    """清空编译缓存（测试用）。"""
    get_compiled_graph.cache_clear()
