"""The QLĐT timetable into the calendar over MCP (docs/mcp_plan.md M3): read_portal_timetable, then
draft_portal_timetable_calendar / draft_portal_timetable_refresh draft in a hidden session and wait on the MCP page;
only «Cho phép một lần» there saves."""
import asyncio
import threading
import time
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.mcp import approvals, catalog, protocol, routes
from app.main import app
from app.skill_runtime.academic_registration import qldt_portal
from app.skill_runtime.personal_calendar import telegram_calendar
from tests.personal_calendar.test_portal_timetable import READ, changed_read
from tests.personal_calendar.test_portal_timetable import clock  # noqa: F401  (autouse: the clock and an empty read)

PAGE = {"Origin": "http://127.0.0.1:8000"}
REPO_SERVERS = Path(__file__).resolve().parents[2] / "mcp_servers"
SERVER = "timetable_lookup"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(catalog, "MCP_ROOT", REPO_SERVERS)
    return TestClient(app)


def call(tool: str, arguments: dict | None = None) -> dict:
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments or {}}}
    return asyncio.run(protocol.handle(SERVER, message, routes.forwarder(app)))["result"]


def call_in_background(tool: str, arguments: dict | None = None) -> tuple[threading.Thread, dict]:
    out: dict = {}
    thread = threading.Thread(target=lambda: out.update(result=call(tool, arguments)))
    thread.start()
    return thread, out


def waiting_call() -> dict:
    for _ in range(200):
        if approvals.waiting():
            return approvals.waiting()[0]
        time.sleep(0.05)
    raise AssertionError("no call waits")


def saved() -> dict:
    return {event["class_code"]: event for event in telegram_calendar.all_events()}


def test_the_tools_are_write_tools_of_the_timetable_server(client):
    tools = {tool["name"]: tool for tool in catalog.get_server(SERVER)["tools"]}
    for name in ("draft_portal_timetable_calendar", "draft_portal_timetable_refresh"):
        assert tools[name]["path"] == f"/v1/drafts/timetable-lookup/{name}"


def test_a_draft_needs_a_read_first_and_nothing_waits(client):
    result = call("draft_portal_timetable_calendar")
    assert result["isError"] is True and "read_portal_timetable" in result["content"][0]["text"]
    assert approvals.waiting() == [] and saved() == {}


def test_read_then_into_the_calendar_only_after_the_page_approves(client):
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        read = call("read_portal_timetable")
    assert read["isError"] is False and "175613" in read["content"][0]["text"]
    thread, out = call_in_background("draft_portal_timetable_calendar", {"codes": ["172188", "175613"]})
    waiting = waiting_call()
    assert "172188" in waiting["preview"] and "Nhắn '" not in waiting["preview"]
    assert saved() == {}                                                    # nothing before the button
    client.post(f"/v1/mcp/calls/{waiting['id']}/approve", json={}, headers=PAGE)
    thread.join(20)
    result = out["result"]
    assert result["isError"] is False and "Đã lưu" in result["content"][0]["text"], result
    assert sorted(saved()) == ["172188", "175613"]


def test_declined_saves_nothing(client):
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        call("read_portal_timetable")
    thread, out = call_in_background("draft_portal_timetable_calendar")
    waiting = waiting_call()
    client.post(f"/v1/mcp/calls/{waiting['id']}/decline", json={}, headers=PAGE)
    thread.join(20)
    assert out["result"]["isError"] is True and saved() == {}


def test_refresh_fixes_a_room_only_after_the_page_approves(client):
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        call("read_portal_timetable")
        thread, out = call_in_background("draft_portal_timetable_calendar")
        waiting = waiting_call()
        client.post(f"/v1/mcp/calls/{waiting['id']}/approve", json={}, headers=PAGE)
        thread.join(20)
    before = saved()
    assert before["172188"]["room"] == "D3-101"
    with patch.object(qldt_portal.portal, "run", return_value=changed_read()):
        call("read_portal_timetable")
        thread, out = call_in_background("draft_portal_timetable_refresh")
        waiting = waiting_call()
        assert "phòng D3-101 → D9-201" in waiting["preview"], waiting["preview"]
        assert saved()["172188"]["room"] == "D3-101"
        client.post(f"/v1/mcp/calls/{waiting['id']}/approve", json={}, headers=PAGE)
        thread.join(20)
    assert out["result"]["isError"] is False, out["result"]
    assert saved()["172188"]["room"] == "D9-201" and saved()["172188"]["id"] == before["172188"]["id"]
