"""Tool draft_portal_timetable_refresh (runs: app, approval: draft): like draft_portal_timetable_calendar, through the
app's own MCP endpoint; nothing to fix is a plain answer, a refusal before any draft is INVALID_INPUT."""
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


def test_nothing_to_fix_is_the_apps_answer() -> None:
    run, seen = executor("Lịch học đã lưu khớp với QLĐT; không có gì cần sửa.")
    outcome = run.call("draft_portal_timetable_refresh", {})
    assert outcome.structured == {"text": "Lịch học đã lưu khớp với QLĐT; không có gì cần sửa."}
    assert json.loads(seen[0].content)["params"] == {"name": "draft_portal_timetable_refresh", "arguments": {}}


def test_no_portal_reading_first_is_invalid_input() -> None:
    run, _ = executor('HTTP 409: {"detail":"Chưa có thời khóa biểu QLĐT đọc trong 30 phút qua: gọi '
                      'read_portal_timetable trước."}', failed=True)
    outcome = run.call("draft_portal_timetable_refresh", {})
    assert outcome.error.code.value == "INVALID_INPUT" and outcome.error.message.startswith("Chưa có thời khóa biểu")


def test_expired_wait_is_permission_denied() -> None:
    run, _ = executor("Sinh viên không duyệt kịp thời hạn lời gọi này trên trang MCP của BK-Agent; không có gì được "
                      "thực hiện.", failed=True)
    assert run.call("draft_portal_timetable_refresh", {}).error.code.value == "PERMISSION_DENIED"


def test_no_argument_accepted() -> None:
    run, seen = executor("x")
    assert run.call("draft_portal_timetable_refresh", {"source": "qldt"}).error.code.value == "INVALID_INPUT"
    assert seen == []
