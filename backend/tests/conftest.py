"""pytest 共享夹具。

测试环境不依赖真实的 ``backend/.env``：在导入应用之前先把必需配置注入
环境变量（pydantic-settings 中环境变量优先级高于 .env 文件），这样
CI 上没有密钥也能跑全部用例。
"""

from __future__ import annotations

import os

# 必须在导入 app.* 之前设置：app/api/main.py 在模块级就读取了配置
os.environ.setdefault("AMAP_API_KEY", "test-amap-key")
os.environ.setdefault("LLM_API_KEY", "sk-test-llm-key")
os.environ.setdefault("LLM_BASE_URL", "https://api.deepseek.com")
os.environ.setdefault("LLM_MODEL_ID", "deepseek-chat")
os.environ.setdefault("UNSPLASH_ACCESS_KEY", "test-unsplash-key")
os.environ.setdefault("LOG_LEVEL", "WARNING")
os.environ.setdefault("RATE_LIMIT_PER_MINUTE", "0")
os.environ.setdefault("AMAP_MIN_INTERVAL", "0")

from collections.abc import Iterator  # noqa: E402

import pytest  # noqa: E402

from app.config import reset_settings_cache  # noqa: E402
from app.models.schemas import (  # noqa: E402
    Attraction,
    DayPlan,
    Hotel,
    Location,
    Meal,
    TripPlan,
    WeatherInfo,
)


@pytest.fixture(autouse=True)
def _clean_caches() -> Iterator[None]:
    """每个用例前后清空单例缓存，避免用例间互相污染。"""
    reset_settings_cache()
    yield
    reset_settings_cache()
    import app.services.amap_service as amap_module
    import app.services.trip_planner_service as planner_module
    import app.services.unsplash_service as unsplash_module

    amap_module._client = None
    unsplash_module._service = None
    planner_module._service = None


@pytest.fixture
def sample_poi_attraction() -> Attraction:
    return Attraction(
        name="杭州西湖风景名胜区",
        address="龙井路1号",
        location=Location(longitude=120.121358, latitude=30.222692),
        visit_duration=120,
        description="西湖景区",
        poi_id="B023B13L9M",
        ticket_price=0,
    )


@pytest.fixture
def sample_weather() -> list[WeatherInfo]:
    return [
        WeatherInfo(
            date="2026-11-01",
            day_weather="多云",
            night_weather="晴",
            day_temp=20,
            night_temp=12,
            wind_direction="西南",
            wind_power="1-3",
        ),
        WeatherInfo(
            date="2026-11-02",
            day_weather="晴",
            night_weather="晴",
            day_temp=22,
            night_temp=14,
            wind_direction="南",
            wind_power="1-3",
        ),
    ]


@pytest.fixture
def sample_plan(sample_poi_attraction: Attraction, sample_weather: list[WeatherInfo]) -> TripPlan:
    hotel = Hotel(name="如家酒店", address="西湖区", estimated_cost=300, poi_id="H1")
    return TripPlan(
        city="杭州",
        start_date="2026-11-01",
        end_date="2026-11-02",
        days=[
            DayPlan(
                date="2026-11-01",
                day_index=0,
                description="第一天",
                hotel=hotel,
                attractions=[sample_poi_attraction],
                meals=[
                    Meal(type="breakfast", name="早餐", estimated_cost=20),
                    Meal(type="lunch", name="午餐", estimated_cost=50),
                    Meal(type="dinner", name="晚餐", estimated_cost=60),
                ],
            ),
            DayPlan(
                date="2026-11-02",
                day_index=1,
                description="第二天",
                hotel=hotel,
                attractions=[sample_poi_attraction],
                meals=[
                    Meal(type="breakfast", name="早餐", estimated_cost=20),
                    Meal(type="lunch", name="午餐", estimated_cost=50),
                    Meal(type="dinner", name="晚餐", estimated_cost=60),
                ],
            ),
        ],
        weather_info=sample_weather,
        overall_suggestions="建议早点出门",
    )
