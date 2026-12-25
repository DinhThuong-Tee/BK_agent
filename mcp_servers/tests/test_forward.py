"""How ``runs: app`` tools hand their work to the app (core/forward.py): the request each sends, and how the app's
answers become results or error codes. tests/core/test_mcp_server_forward.py runs the same against the real app."""
from __future__ import annotations

import json
from types import SimpleNamespace

import httpx
import pytest

from mcp_servers.core import forward
from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.core.upstream import AppClient


KEY = "k" * 40


def context(handler) -> tuple[SimpleNamespace, list]:
    seen = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    client = AppClient("http://127.0.0.1:8000", 5, transport=httpx.MockTransport(record), sleep=lambda seconds: None)
    return SimpleNamespace(request_id="r1", upstream=client, config=SimpleNamespace(app_key=KEY)), seen


def rpc_answer(text: str, failed: bool = False) -> httpx.Response:
    return httpx.Response(200, json={"jsonrpc": "2.0", "id": "r1",
                                     "result": {"content": [{"type": "text", "text": text}], "isError": failed}})


def test_read_tool_posts_the_arguments_and_returns_data_with_text() -> None:
    ctx, seen = context(lambda request: httpx.Response(200, json={"text": "Bảng", "data": {"found": True, "classes": 2,
                                                                                          "text": "Bảng"}}))
    assert forward.read_tool(ctx, "timetable-lookup", "read_portal_timetable", {}, 9) == {
        "found": True, "classes": 2, "text": "Bảng"}
    assert seen[0].url.path == "/v1/tools/timetable-lookup/read_portal_timetable" and json.loads(seen[0].content) == {}
    assert seen[0].extensions["timeout"]["read"] == 9


def test_read_tool_text_comes_from_the_render_when_data_has_none() -> None:
    ctx, _ = context(lambda request: httpx.Response(200, json={"text": "Dữ liệu đồ thị:", "data": {"nodes": []}}))
    assert forward.read_tool(ctx, "s", "t", {}, 5) == {"nodes": [], "text": "Dữ liệu đồ thị:"}


def test_read_tool_refused_by_the_app_is_invalid_input_and_not_retried() -> None:
    ctx, seen = context(lambda request: httpx.Response(409, json={"detail": "Gọi read_portal_timetable trước."}))
    with pytest.raises(ToolError) as raised:
        forward.read_tool(ctx, "s", "t", {}, 5)
    assert raised.value.code is ErrorCode.INVALID_INPUT and raised.value.message == "Gọi read_portal_timetable trước."
    assert len(seen) == 1


def test_read_tool_not_json_is_upstream_error() -> None:
    ctx, _ = context(lambda request: httpx.Response(200, text="<html>"))
    with pytest.raises(ToolError) as raised:
        forward.read_tool(ctx, "s", "t", {}, 5)
    assert raised.value.code is ErrorCode.UPSTREAM_ERROR


def test_draft_tool_calls_the_apps_drafts_endpoint_and_returns_the_receipt() -> None:
    ctx, seen = context(lambda request: rpc_answer("Đã lưu lịch 3 lớp."))
    assert forward.draft_tool(ctx, "draft_portal_timetable_calendar", {"codes": []}, 7) == {
        "text": "Đã lưu lịch 3 lớp."}
    assert seen[0].url.path == "/v1/mcp/server/drafts" and len(seen) == 1
    assert seen[0].headers["x-bk-agent-key"] == KEY  # only the app's own agent drafts (DECISIONS.md D32)
    assert json.loads(seen[0].content) == {"jsonrpc": "2.0", "id": "r1", "method": "tools/call", "params": {
        "name": "draft_portal_timetable_calendar", "arguments": {"codes": []}}}


def test_draft_tool_without_a_draft_returns_the_apps_words() -> None:
    ctx, _ = context(lambda request: rpc_answer("Không có lớp nào cần sửa."))
    assert forward.draft_tool(ctx, "t", {}, 5) == {"text": "Không có lớp nào cần sửa."}


@pytest.mark.parametrize("text, code", [
    ("Sinh viên từ chối lời gọi này trên trang MCP của BK-Agent; không có gì được thực hiện.",
     ErrorCode.PERMISSION_DENIED),
    ("Sinh viên không duyệt kịp thời hạn lời gọi này trên trang MCP của BK-Agent; không có gì được thực hiện.",
     ErrorCode.PERMISSION_DENIED),
    ('HTTP 409: {"detail":"Chưa có thời khóa biểu QLĐT đọc trong 30 phút qua."}', ErrorCode.INVALID_INPUT),
    ("Đã có nhiều lời gọi đang chờ sinh viên duyệt; không lập thêm. Thử lại sau.", ErrorCode.UPSTREAM_ERROR),
])
def test_draft_tool_failures(text, code) -> None:
    ctx, _ = context(lambda request: rpc_answer(text, failed=True))
    with pytest.raises(ToolError) as raised:
        forward.draft_tool(ctx, "t", {}, 5)
    assert raised.value.code is code
    if code is ErrorCode.INVALID_INPUT:
        assert raised.value.message == "Chưa có thời khóa biểu QLĐT đọc trong 30 phút qua."
    else:
        assert raised.value.message == text
    if code is ErrorCode.PERMISSION_DENIED:
        assert raised.value.hint == forward.APPROVAL_HINT


def test_draft_tool_protocol_error_and_app_down() -> None:
    ctx, _ = context(lambda request: httpx.Response(200, json={"jsonrpc": "2.0", "id": "r1",
                                                               "error": {"code": -32602, "message": "Unknown tool: x"}}))
    with pytest.raises(ToolError) as raised:
        forward.draft_tool(ctx, "x", {}, 5)
    assert raised.value.code is ErrorCode.UPSTREAM_ERROR and "Unknown tool" in raised.value.message

    def down(request):
        raise httpx.ConnectError("refused")

    ctx, seen = context(down)
    with pytest.raises(ToolError) as raised:
        forward.draft_tool(ctx, "t", {}, 5)
    assert raised.value.code is ErrorCode.UPSTREAM_ERROR and len(seen) == 1  # a draft is never sent twice


def test_a_draft_the_app_refuses_is_permission_denied_and_sent_once() -> None:
    """The app drafts only for a call with its key: PERMISSION_DENIED with its words, sent once, never worked around."""
    words = "Tool t ghi vào lịch hay đăng ký của người dùng BK-Agent, chỉ agent của BK-Agent gọi được."
    ctx, seen = context(lambda request: httpx.Response(200, json={"jsonrpc": "2.0", "id": "r1",
                                                                  "error": {"code": -32001, "message": words}}))
    with pytest.raises(ToolError) as raised:
        forward.draft_tool(ctx, "t", {}, 5)
    assert raised.value.code is ErrorCode.PERMISSION_DENIED and raised.value.message == words
    assert raised.value.hint == forward.APP_ONLY_HINT and len(seen) == 1


@pytest.mark.parametrize("answer, result", [
    ({"found": True, "status": "finished", "text": "| GPA |"}, {"found": True, "text": "| GPA |"}),
    ({"found": False, "status": "declined", "text": "Người dùng từ chối."}, {"found": False, "text": "Người dùng từ chối."}),
])
def test_guest_portal_asks_the_app_for_a_window_of_the_guests_own(answer, result) -> None:
    ctx, seen = context(lambda request: httpx.Response(200, json=answer))
    assert forward.guest_portal(ctx, "gpa") == result
    assert seen[0].url.path == "/v1/guest-portal/gpa" and len(seen) == 1 and seen[0].extensions["timeout"]["read"] == 290


def test_guest_portal_is_not_retried_and_not_guessed() -> None:
    ctx, seen = context(lambda request: httpx.Response(200, json={}))
    with pytest.raises(ToolError) as raised:
        forward.guest_portal(ctx, "gpa")
    assert raised.value.code is ErrorCode.UPSTREAM_ERROR and len(seen) == 1
    ctx, seen = context(lambda request: httpx.Response(500, json={"detail": "lỗi"}))
    with pytest.raises(ToolError):
        forward.guest_portal(ctx, "gpa")
    assert len(seen) == 1  # a second try would open a second window
