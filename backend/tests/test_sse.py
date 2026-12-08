"""SSE 流式端点测试。"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.core.errors import PlanGenerationError
from app.models.schemas import TripPlan
from app.services.trip_planner_service import ProgressEvent, get_trip_planner_service


class StubService:
    """替换真实服务，避免测试依赖 LLM 与高德。"""

    def __init__(self, *, fail: bool = False) -> None:
        self._fail = fail

    async def stream_plan(self, request: Any) -> AsyncIterator[Any]:
        yield ProgressEvent(stage="start", message="开始", progress=2, data={})
        yield ProgressEvent(
            stage="resolve_city", message="解析城市", progress=10, data={}
        )
        if self._fail:
            raise PlanGenerationError("模拟失败", detail={"x": 1})
        yield ProgressEvent(
            stage="done", message="完成", progress=100, data={"elapsed_ms": 1000}
        )
        yield _plan_stub()


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def _reset_service() -> None:
    from app.services import trip_planner_service as module

    module._service = None
    yield
    module._service = None


def _override(service: Any) -> None:
    app.dependency_overrides[get_trip_planner_service] = lambda: service


def _parse_sse(text: str) -> list[tuple[str, dict[str, Any]]]:
    """把 SSE 文本解析成 ``[(event_type, data), ...]``。

    服务端把事件类型放在 JSON 的 ``type`` 字段里（``event:`` 行只用于
    终止标记 ``end``），所以这里优先读 payload["type"]。
    """
    events: list[tuple[str, dict[str, Any]]] = []
    for block in text.split("\n\n"):
        lines = [ln for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        event_type: str | None = None
        data_lines: list[str] = []
        for line in lines:
            if line.startswith("event:"):
                event_type = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data_lines.append(line[len("data:") :].strip())
        if not data_lines:
            continue
        raw = "\n".join(data_lines)
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {"_raw": raw}
        resolved = event_type or str(payload.get("type", "message"))
        events.append((resolved, payload))
    return events


class TestSSEEndpoint:
    def test_stream_returns_event_stream_content_type(self, client: TestClient) -> None:
        _override(StubService())
        try:
            with client.stream(
                "POST",
                "/api/trip/plan/stream",
                json={
                    "city": "杭州",
                    "start_date": "2026-11-01",
                    "end_date": "2026-11-02",
                },
            ) as response:
                assert response.status_code == 200
                assert "text/event-stream" in response.headers["content-type"]
        finally:
            app.dependency_overrides.clear()

    def test_stream_emits_progress_and_result(self, client: TestClient) -> None:
        _override(StubService())
        try:
            r = client.post(
                "/api/trip/plan/stream",
                json={
                    "city": "杭州",
                    "start_date": "2026-11-01",
                    "end_date": "2026-11-02",
                },
            )
        finally:
            app.dependency_overrides.clear()

        assert r.status_code == 200
        events = _parse_sse(r.text)
        types = [e[0] for e in events]
        assert "progress" in types
        assert "result" in types
        assert types[-1] == "end"

        progress_payloads = [d for t, d in events if t == "progress"]
        progresses = [p["progress"] for p in progress_payloads]
        assert progresses == sorted(progresses)

    def test_stream_result_contains_plan(self, client: TestClient) -> None:
        _override(StubService())
        try:
            r = client.post(
                "/api/trip/plan/stream",
                json={
                    "city": "杭州",
                    "start_date": "2026-11-01",
                    "end_date": "2026-11-02",
                },
            )
        finally:
            app.dependency_overrides.clear()

        events = _parse_sse(r.text)
        result = next(d for t, d in events if t == "result")
        assert result["data"]["city"] == "杭州"
        assert len(result["data"]["days"]) == 2

    def test_stream_emits_error_event_on_failure(self, client: TestClient) -> None:
        _override(StubService(fail=True))
        try:
            r = client.post(
                "/api/trip/plan/stream",
                json={
                    "city": "杭州",
                    "start_date": "2026-11-01",
                    "end_date": "2026-11-02",
                },
            )
        finally:
            app.dependency_overrides.clear()

        events = _parse_sse(r.text)
        types = [e[0] for e in events]
        assert "error" in types
        error_payload = next(d for t, d in events if t == "error")
        assert "模拟失败" in error_payload["message"]

    def test_stream_validates_request(self, client: TestClient) -> None:
        r = client.post(
            "/api/trip/plan/stream",
            json={"city": "杭州", "start_date": "2026-11-05", "end_date": "2026-11-01"},
        )
        assert r.status_code == 422

    def test_stream_sets_no_buffering_header(self, client: TestClient) -> None:
        """SSE 必须禁用代理缓冲，否则进度事件会被攒到最后一次性吐出。"""
        _override(StubService())
        try:
            with client.stream(
                "POST",
                "/api/trip/plan/stream",
                json={
                    "city": "杭州",
                    "start_date": "2026-11-01",
                    "end_date": "2026-11-02",
                },
            ) as response:
                assert response.headers.get("x-accel-buffering") == "no"
        finally:
            app.dependency_overrides.clear()


def _plan_stub() -> TripPlan:
    from app.models.schemas import DayPlan

    return TripPlan(
        city="杭州",
        start_date="2026-11-01",
        end_date="2026-11-02",
        days=[
            DayPlan(date="2026-11-01", day_index=0, description="d1"),
            DayPlan(date="2026-11-02", day_index=1, description="d2"),
        ],
    )
