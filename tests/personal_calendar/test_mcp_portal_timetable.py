"""The QLĐT timetable into the calendar over MCP (docs/mcp_plan.md M3): read_portal_timetable, then
draft_portal_timetable_calendar / draft_portal_timetable_refresh draft in a hidden session and wait on the MCP page;
only «Cho phép một lần» there saves. Since đợt 2 the tools are those of the MCP server mcp_servers: the read runs
on it (in this process, tests/conftest.py), the drafts reach the app at POST /v1/mcp/server/drafts."""
import asyncio
import threading
import time
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.mcp import approvals, routes, server_link, server_page
from app.main import app
from app.skill_runtime.academic_registration import qldt_portal
from app.skill_runtime.personal_calendar import telegram_calendar
from tests.personal_calendar.test_portal_timetable import READ, changed_read
from tests.personal_calendar.test_portal_timetable import clock  # noqa: F401  (autouse: the clock and an empty read)

PAGE = {"Origin": "http://127.0.0.1:8000"}
GROUP = "timetable"  # the sub-server of the portal timetable tools


@pytest.fixture
def client():
    server_link.set_switch(GROUP, True)  # the test's copy of servers.yaml (tests/conftest.py)
    return TestClient(app)


def call(tool: str, arguments: dict | None = None) -> dict:
    """An MCP result (``isError``, ``content``) of one tool of mcp_servers."""
    if server_link.manifests()[tool].get("approval") != "draft":
        answer = server_link.call(tool, arguments or {})
        text = answer["text"] if answer["failed"] else server_link.text_of(answer["data"])
        return {"isError": answer["failed"], "content": [{"type": "text", "text": text}]}
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments or {}}}
    return asyncio.run(server_page.call_draft_tool(message, routes.forwarder(app)))["result"]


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


def test_the_tools_are_drafting_tools_of_the_timetable_group(client):
    manifests = server_link.manifests()
    for name in ("draft_portal_timetable_calendar", "draft_portal_timetable_refresh"):
        assert manifests[name]["approval"] == "draft" and manifests[name]["server"] == GROUP
        assert manifests[name]["skills"] == ["timetable-lookup"]  # the draft: /v1/drafts/timetable-lookup/<name>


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
