"""Tool draft_portal_timetable_calendar (runs: app, approval: draft): the call goes to the app's own MCP endpoint, so
the draft and «Cho phép một lần» are the app's; a refusal or an expired wait is PERMISSION_DENIED, never sent twice.
tests/core/test_mcp_server_forward.py runs drafting tools against the real app."""
from __future__ import annotations

import json

import httpx

from mcp_servers.core.config import Config
from mcp_servers.core.executor import Executor
from mcp_servers.core.registry import load
from mcp_servers.core.upstream import AppClient
from mcp_servers.tests.app_tools import AppExecutor


def executor(text: str, failed: bool = False) -> tuple[Executor, list]:
    seen = []

    def record(request):
        seen.append(request)
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": "x",
                                         "result": {"content": [{"type": "text", "text": text}], "isError": failed}})

    client = AppClient("http://127.0.0.1:8000", 5, transport=httpx.MockTransport(record), sleep=lambda seconds: None)
    return AppExecutor(load(Config()), Config(), upstream=client), seen


def test_approved_draft_gives_the_receipt() -> None:
    run, seen = executor("Đã lưu lịch 2 lớp.")
    outcome = run.call("draft_portal_timetable_calendar", {"codes": ["700001", "IT1110"]})
    assert outcome.error is None and outcome.structured == {"text": "Đã lưu lịch 2 lớp."}
    sent = json.loads(seen[0].content)
    assert seen[0].url.path == "/v1/mcp/server/drafts" and sent["method"] == "tools/call"
    assert sent["params"] == {"name": "draft_portal_timetable_calendar", "arguments": {"codes": ["700001", "IT1110"]}}
    assert seen[0].extensions["timeout"]["read"] == 230


def test_no_codes_means_every_class_read() -> None:
    run, seen = executor("Đã lưu lịch 5 lớp.")
    run.call("draft_portal_timetable_calendar", {})
    assert json.loads(seen[0].content)["params"]["arguments"] == {"codes": []}


def test_declined_is_permission_denied_and_sent_once() -> None:
    run, seen = executor("Sinh viên từ chối lời gọi này trên trang MCP của BK-Agent; không có gì được thực hiện.",
                         failed=True)
    outcome = run.call("draft_portal_timetable_calendar", {"codes": []})
    assert outcome.error.code.value == "PERMISSION_DENIED" and len(seen) == 1


def test_bad_codes_are_refused_before_the_app_is_called() -> None:
    run, seen = executor("x")
    for arguments in ({"codes": "700001"}, {"codes": [1]}, {"codes": ["1"] * 31}, {"codes": [], "all": True}):
        assert run.call("draft_portal_timetable_calendar", arguments).error.code.value == "INVALID_INPUT"
    assert seen == []
