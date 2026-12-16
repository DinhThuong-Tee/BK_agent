"""The ``runs: app`` tools of the MCP server ``mcp_servers`` (docs/mcp_server_plan.md, bước 4b) against the real app:
the tool's client talks to the app in this process, so the read, the draft, the wait on the MCP page and the receipt
are the app's own. The new tool's result equals the old MCP tool's; a draft is saved only after «Cho phép một lần»."""
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.mcp import approvals, catalog, protocol
from app.main import app
from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.core.upstream import AppClient
from mcp_servers.tools.draft_portal_timetable_calendar import handler as draft_calendar
from mcp_servers.tools.draft_portal_timetable_refresh import handler as draft_refresh
from mcp_servers.tools.read_portal_timetable import handler as read_portal
from skills.academic_registration.scripts import qldt_portal
from skills.personal_calendar.scripts import telegram_calendar
from skills.timetable_lookup.scripts import portal_timetable
from tests.personal_calendar.test_portal_timetable import NOW, READ

PAGE = {"Origin": "http://127.0.0.1:8000"}
REPO_SERVERS = Path(__file__).resolve().parents[2] / "mcp_servers"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(catalog, "MCP_ROOT", REPO_SERVERS)
    portal_timetable._last.clear()
    monkeypatch.setattr(portal_timetable, "now_local", lambda: NOW)
    monkeypatch.setattr("app.core.tasks.task_agent.now_local", lambda: NOW)
    yield TestClient(app)
    portal_timetable._last.clear()


@pytest.fixture
def switched_on(monkeypatch):
    """The student turned «Cho agent ngoài gọi» on for timetable_lookup (in memory: the repo's server.yaml stays)."""
    real = catalog.get_server

    def get_server(name):
        server = real(name)
        return {**server, "external": True} if server and name == "timetable_lookup" else server

    monkeypatch.setattr(catalog, "get_server", get_server)


@pytest.fixture
def context(client):
    """What a handler gets in the MCP server, its app client wired to the app of this process."""
    def to_app(request: httpx.Request) -> httpx.Response:
        answer = client.request(request.method, request.url.path, content=request.content,
                                headers={"content-type": request.headers.get("content-type", "")})
        return httpx.Response(answer.status_code, headers={"content-type": answer.headers.get("content-type", "")},
                              content=answer.content)

    upstream = AppClient("http://127.0.0.1:8000", 30, transport=httpx.MockTransport(to_app))
    yield SimpleNamespace(request_id="r1", upstream=upstream)
    upstream.close()


def in_background(function, *arguments):
    out = {}

    def run():
        try:
            out["result"] = function(*arguments)
        except ToolError as error:
            out["error"] = error

    thread = threading.Thread(target=run)
    thread.start()
    return thread, out


def waiting_call() -> dict:
    for _ in range(200):
        if approvals.waiting():
            return approvals.waiting()[0]
        time.sleep(0.05)
    raise AssertionError("no call waits")


def test_the_read_equals_the_old_mcp_tool(client, context):
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        new = read_portal.run({}, context)
        old = client.post("/v1/tools/timetable-lookup/read_portal_timetable", json={}).json()
    assert new == {**old["data"], "text": old["text"]}
    assert new["found"] is True and new["classes"] == 4 and "172188" in new["text"]


def test_a_read_that_fails_says_why(client, context):
    with patch.object(qldt_portal.portal, "run", return_value={"status": "unavailable"}):
        new = read_portal.run({}, context)
    assert new["found"] is False and new["text"] == portal_timetable.note("unavailable")


def test_the_calendar_draft_is_saved_only_after_the_page_approves(client, context, switched_on):
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        read_portal.run({}, context)
    thread, out = in_background(draft_calendar.run, {"codes": ["172188"]}, context)
    call = waiting_call()
    assert call["drafts"] is True and "172188" in call["preview"] and telegram_calendar.all_events() == []
    assert client.post(f"/v1/mcp/calls/{call['id']}/approve", json={}, headers=PAGE).status_code == 200
    thread.join(20)
    assert "error" not in out and out["result"]["text"].startswith("Đã lưu")
    assert [event["class_code"] for event in telegram_calendar.all_events()] == ["172188"]


def test_a_declined_draft_saves_nothing_and_is_permission_denied(client, context, switched_on):
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        read_portal.run({}, context)
    thread, out = in_background(draft_calendar.run, {"codes": []}, context)
    call = waiting_call()
    assert client.post(f"/v1/mcp/calls/{call['id']}/decline", json={}, headers=PAGE).status_code == 200
    thread.join(20)
    assert out["error"].code is ErrorCode.PERMISSION_DENIED and "từ chối" in out["error"].message
    assert telegram_calendar.all_events() == []


def test_a_draft_without_a_reading_first_is_invalid_input(client, context, switched_on):
    with pytest.raises(ToolError) as raised:
        draft_refresh.run({}, context)
    assert raised.value.code is ErrorCode.INVALID_INPUT
    assert raised.value.message.startswith("Chưa có thời khóa biểu QLĐT đọc trong 30 phút qua")
    assert approvals.waiting() == []


def test_the_switch_off_refuses_the_draft_and_nothing_waits(client, context):
    """«Cho agent ngoài gọi» is off by default for timetable_lookup: the app refuses this server as it refuses any
    outside agent, and the tool says what the student can do; nothing is drafted or saved."""
    assert catalog.get_server("timetable_lookup")["external"] is False
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        read_portal.run({}, context)
    with pytest.raises(ToolError) as raised:
        draft_calendar.run({"codes": []}, context)
    assert raised.value.code is ErrorCode.PERMISSION_DENIED and "Cho agent ngoài gọi" in raised.value.message
    assert "timetable_lookup" in raised.value.hint
    assert approvals.waiting() == [] and telegram_calendar.all_events() == []


def test_the_declined_words_start_as_the_server_expects():
    from mcp_servers.core import forward

    for status in (approvals.DECLINED, approvals.EXPIRED):
        text = protocol.DECLINED_TEXT.format(why=protocol._why(status), done="thực hiện")
        assert text.startswith(forward.DECLINED_START)
