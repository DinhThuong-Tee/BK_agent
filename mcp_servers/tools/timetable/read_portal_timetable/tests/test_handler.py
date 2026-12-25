"""Tool read_portal_timetable (runs: app): through the executor, the app's /v1/tools answer becomes the result, a
refusal or an app that is down becomes an error code; nothing is retried (one Chrome window, one sign-in).
tests/core/test_mcp_server_forward.py runs it against the real app."""
from __future__ import annotations

import json

import httpx

from mcp_servers.core.config import Config
from mcp_servers.core.executor import Executor
from mcp_servers.core.registry import load
from mcp_servers.core.upstream import AppClient
from mcp_servers.tests.app_tools import AppExecutor


def executor(handler) -> tuple[Executor, list]:
    seen = []

    def record(request):
        seen.append(request)
        return handler(request)

    client = AppClient("http://127.0.0.1:8000", 5, transport=httpx.MockTransport(record), sleep=lambda seconds: None)
    return AppExecutor(load(Config()), Config(), upstream=client), seen


def test_the_apps_reading_is_the_result() -> None:
    data = {"found": True, "classes": 2, "text": "| Lớp | Phòng |\n|---|---|\n| 700001 | D9-105 |"}
    run, seen = executor(lambda request: httpx.Response(200, json={"text": data["text"], "data": data}))
    outcome = run.call("read_portal_timetable", {})
    assert outcome.error is None and outcome.structured == data
    assert seen[0].url.path == "/v1/tools/timetable-lookup/read_portal_timetable" and json.loads(seen[0].content) == {}
    assert seen[0].extensions["timeout"]["read"] == 110


def test_not_signed_in_is_found_false_not_an_error() -> None:
    data = {"found": False, "classes": 0, "text": "Chưa đăng nhập QLĐT trong 60 giây."}
    run, _ = executor(lambda request: httpx.Response(200, json={"text": data["text"], "data": data}))
    assert run.call("read_portal_timetable", {}).structured == data


def test_app_down_is_upstream_error_once() -> None:
    def down(request):
        raise httpx.ConnectError("refused")

    run, seen = executor(down)
    outcome = run.call("read_portal_timetable", {})
    assert outcome.error.code.value == "UPSTREAM_ERROR" and len(seen) == 1


def test_arguments_are_refused_before_the_app_is_called() -> None:
    run, seen = executor(lambda request: httpx.Response(200, json={}))
    assert run.call("read_portal_timetable", {"semester": "20261"}).error.code.value == "INVALID_INPUT" and seen == []
