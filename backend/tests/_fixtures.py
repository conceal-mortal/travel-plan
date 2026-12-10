"""共享高德测试数据与响应构造函数。"""

from __future__ import annotations

import httpx

BASE = "https://restapi.amap.com"

DISTRICT_OK = {
    "status": "1", "info": "OK", "infocode": "10000",
    "districts": [{"adcode": "330100", "citycode": "0571", "center": "120.209903,30.246566", "level": "city"}],
}
DISTRICT_EMPTY = {"status": "1", "info": "OK", "infocode": "10000", "districts": []}

POI_OK = {
    "status": "1", "info": "OK", "infocode": "10000", "count": "2",
    "pois": [
        {
            "id": "B023B13L9M", "name": "杭州西湖风景名胜区", "type": "风景名胜;公园广场;公园",
            "address": "龙井路1号", "location": "120.121358,30.222692", "tel": [],
            "biz_ext": {"rating": "4.7", "cost": []}, "photos": [{"url": "https://img.example/x.jpg"}],
        },
        {
            "id": "B0FFH", "name": "断桥残雪", "type": "风景名胜", "address": [],
            "location": "120.147,30.259", "tel": "0571-1234",
            "biz_ext": {"rating": [], "cost": "0"}, "photos": [],
        },
    ],
}

WEATHER_OK = {
    "status": "1", "info": "OK", "infocode": "10000",
    "forecasts": [{
        "city": "杭州市",
        "casts": [
            {"date": "2026-11-01", "dayweather": "多云", "nightweather": "晴", "daytemp": "20", "nighttemp": "12", "daywind": "西南", "daypower": "1-3"},
            {"date": "2026-11-02", "dayweather": "晴", "nightweather": "晴", "daytemp": "22", "nighttemp": "14", "daywind": "南", "daypower": "1-3"},
        ],
    }],
}


def resp(payload: dict, status: int = 200) -> httpx.Response:
    return httpx.Response(status, json=payload)


def amap_err(info: str = "INVALID_USER_KEY", infocode: str = "10001") -> httpx.Response:
    return resp({"status": "0", "info": info, "infocode": infocode})


def route_ok(distance: str = "500", duration: str = "300", polyline: str | None = None, steps: list[dict] | None = None) -> httpx.Response:
    path: dict = {"distance": distance, "duration": duration}
    if steps is not None:
        path["steps"] = steps
    elif polyline is not None:
        path["steps"] = [{"polyline": polyline}]
    return resp({"status": "1", "info": "OK", "infocode": "10000", "route": {"paths": [path]}})
