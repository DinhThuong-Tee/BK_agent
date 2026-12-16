"""Tool get_program (runs: app): through the executor, the app's /v1/tools answer is the result; nothing is retried (one
Chrome window, one sign-in); arguments are refused before the app is called. tests/core/test_mcp_server_forward.py
runs it against the real app."""
from __future__ import annotations

import json

import httpx

from mcp_servers.tests.app_tools import executor, read


def test_the_apps_reading_is_the_result() -> None:
    data = {"found": True, "text": "| Kỳ | GPA |\n|---|---|\n| 20251 | 3,2 |"}
    run, seen = executor(read(data))
    outcome = run.call("get_program", {})
    assert outcome.error is None and outcome.structured == data
    assert seen[0].url.path == "/v1/tools/academic-progress/get_program" and json.loads(seen[0].content) == {}
    assert seen[0].extensions["timeout"]["read"] == 290


def test_app_down_is_upstream_error_once() -> None:
    def down(request):
        raise httpx.ConnectError("refused")

    run, seen = executor(down)
    assert run.call("get_program", {}).error.code.value == "UPSTREAM_ERROR" and len(seen) == 1


def test_arguments_are_refused_before_the_app_is_called() -> None:
    run, seen = executor(read({}))
    assert run.call("get_program", {"term": "20251"}).error.code.value == "INVALID_INPUT" and seen == []
