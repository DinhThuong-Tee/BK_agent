"""Tool draft_google_copy (runs: app, approval: draft): the query goes as given to the app's own MCP endpoint."""
from __future__ import annotations

import json

import pytest

from mcp_servers.tests.app_tools import executor, rpc


@pytest.mark.parametrize("arguments", [{}, {"query": "Họp nhóm"}])
def test_the_query_goes_as_given_and_the_answer_comes_back(arguments) -> None:
    run, seen = executor(rpc("Đã đưa 2 lịch nhắc lên Google Calendar."))
    outcome = run.call("draft_google_copy", arguments)
    assert outcome.error is None and outcome.structured["text"].startswith("Đã đưa")
    assert seen[0].url.path == "/v1/mcp/server/drafts"
    assert json.loads(seen[0].content)["params"] == {"name": "draft_google_copy", "arguments": arguments}


def test_the_app_refusing_the_caller_is_permission_denied() -> None:
    run, _ = executor(lambda request: __import__("httpx").Response(200, json={
        "jsonrpc": "2.0", "id": "x", "error": {"code": -32001, "message": "Chỉ agent của BK-Agent gọi được."}}))
    error = run.call("draft_google_copy", {}).error
    assert error.code.value == "PERMISSION_DENIED" and "không tự làm thay" in error.hint


@pytest.mark.parametrize("arguments", [{"query": "x" * 201}, {"query": 1}, {"all": True}])
def test_bad_arguments_are_refused_before_the_app_is_called(arguments) -> None:
    run, seen = executor(rpc("x"))
    assert run.call("draft_google_copy", arguments).error.code.value == "INVALID_INPUT" and seen == []
