"""服务模块：高德地图、Unsplash、LLM、行程规划。

注意（循环导入）
----------------
``trip_planner_service`` 依赖 ``agents.graph``，而 ``agents.nodes`` 又依赖
``services.amap_service``。若在本文件里**急切**导入 ``trip_planner_service``，
导入 ``app.agents`` 时就会形成::

    app.agents -> graph -> nodes -> services.__init__
        -> trip_planner_service -> agents.graph（尚未初始化完）-> ImportError

因此 ``TripPlannerService`` 相关符号改为惰性导出（PEP 562 的模块级
``__getattr__``），只在真正被访问时才导入。这样无论先导入 ``app.agents``
还是先导入 ``app.api``，都能正常工作。
"""

from .amap_service import AmapClient, close_amap_client, get_amap_client
from .llm_service import build_chat_model, get_chat_model, get_structured_model
from .unsplash_service import UnsplashClient, close_unsplash_client, get_unsplash_client

# 惰性导出的符号 -> 所在模块
_LAZY_EXPORTS = {
    "ProgressEvent": ".trip_planner_service",
    "TripPlannerService": ".trip_planner_service",
    "get_trip_planner_service": ".trip_planner_service",
    "reset_trip_planner_service": ".trip_planner_service",
}

__all__ = [
    "AmapClient",
    "UnsplashClient",
    "ProgressEvent",
    "TripPlannerService",
    "build_chat_model",
    "close_amap_client",
    "close_unsplash_client",
    "get_amap_client",
    "get_chat_model",
    "get_structured_model",
    "get_trip_planner_service",
    "get_unsplash_client",
    "reset_trip_planner_service",
]


def __getattr__(name: str) -> object:
    """惰性导入行程规划服务，避免包初始化期的循环依赖。"""
    module_name = _LAZY_EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

    from importlib import import_module

    module = import_module(module_name, __name__)
    value = getattr(module, name)
    globals()[name] = value  # 缓存，后续访问走正常属性查找
    return value
