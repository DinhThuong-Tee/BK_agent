"""MCP write tools through TaskAgent drafts (docs/mcp_plan.md M3): a call drafts in a hidden session, waits on the
MCP page with the draft's preview, and only «Cho phép một lần» there runs it, through the chat card's confirmation."""
import asyncio
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import chat_store
from app.core.mcp import approvals, catalog, protocol, routes
from app.main import app
from app.skill_runtime.personal_calendar import telegram_calendar

PAGE = {"Origin": "http://127.0.0.1:8000"}
REPO_SERVERS = Path(__file__).resolve().parents[2] / "mcp_servers"
ADD = {"operation": "add", "events": [{"title": "Họp nhóm đồ án", "day": "2026-12-20", "start": "14:00", "end": "15:00"}]}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(catalog, "MCP_ROOT", REPO_SERVERS)
    return TestClient(app)


def titles():
    return [event["title"] for event in telegram_calendar.all_events()]


def call_in_background(tool: str, arguments: dict) -> tuple[threading.Thread, dict]:
    """The app's own agent calls (in process); the test plays the student on the MCP page meanwhile."""
    out: dict = {}
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}

    def run():
        out["answer"] = asyncio.run(protocol.handle("personal_calendar", message, routes.forwarder(app)))

    thread = threading.Thread(target=run)
    thread.start()
    return thread, out


def waiting_call() -> dict:
    for _ in range(100):
        if approvals.waiting():
            return approvals.waiting()[0]
        time.sleep(0.05)
    raise AssertionError("no call waits")


def test_drafting_writes_nothing_and_returns_the_preview(client):
    answer = client.post("/v1/drafts/personal-calendar/draft_calendar_change", json=ADD, headers=PAGE)
    assert answer.status_code == 200, answer.text
    made = answer.json()
    assert "Họp nhóm đồ án" in made["text"] and "Nhắn '" not in made["text"]
    draft = made["data"]["draft"]
    assert draft["draft_id"] and len(draft["draft_hash"]) == 64
    assert titles() == []
    assert chat_store.conversations() == []  # the hidden session has no messages, so it is not a conversation


def test_approved_on_the_page_the_draft_runs_and_the_agent_gets_the_receipt(client):
    thread, out = call_in_background("draft_calendar_change", ADD)
    call = waiting_call()
    assert call["drafts"] is True and "Họp nhóm đồ án" in call["preview"] and titles() == []
    # a client without the page's Origin cannot approve, and a draft is never let through by the plain decision
    assert client.post(f"/v1/mcp/calls/{call['id']}/approve", json={}).status_code == 403
    with pytest.raises(KeyError):
        approvals.decide(call["id"], True)
    approved = client.post(f"/v1/mcp/calls/{call['id']}/approve", json={}, headers=PAGE)
    assert approved.status_code == 200 and approved.json()["outcome"]["text"].startswith("Đã lưu lịch")
    thread.join(10)
    result = out["answer"]["result"]
    assert result["isError"] is False and result["content"][0]["text"].startswith("Đã lưu lịch")
    assert titles() == ["Họp nhóm đồ án"]
    assert client.post(f"/v1/mcp/calls/{call['id']}/approve", json={}, headers=PAGE).status_code == 409  # once only


def test_declined_or_expired_drafts_write_nothing(client, monkeypatch):
    thread, out = call_in_background("draft_calendar_change", ADD)
    call = waiting_call()
    assert client.post(f"/v1/mcp/calls/{call['id']}/decline", json={}, headers=PAGE).status_code == 200
    thread.join(10)
    assert out["answer"]["result"]["isError"] is True and "từ chối" in out["answer"]["result"]["content"][0]["text"]
    monkeypatch.setattr(approvals, "WAIT_SECONDS", 0.2)
    thread, out = call_in_background("draft_calendar_change", ADD)
    thread.join(10)
    assert "không duyệt kịp" in out["answer"]["result"]["content"][0]["text"]
    assert titles() == []


def test_a_draft_that_needs_more_information_waits_for_nothing(client):
    """No day: the TaskAgent asks back; the agent reads the question and nothing waits on the page."""
    thread, out = call_in_background("draft_calendar_change", {"operation": "add", "events": [{"title": "Họp"}]})
    thread.join(10)
    result = out["answer"]["result"]
    assert result["isError"] is False and result["content"][0]["text"]
    assert approvals.waiting() == [] and titles() == []


def test_bad_arguments_never_draft(client):
    assert client.post("/v1/drafts/personal-calendar/draft_calendar_change", json={"operation": "add"},
                       headers=PAGE).status_code == 422
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": "draft_calendar_change", "arguments": {"operation": "add", "events": ["14:00"]}}}
    result = asyncio.run(protocol.handle("personal_calendar", message, routes.forwarder(app)))["result"]
    assert result["isError"] is True and approvals.waiting() == []


def test_write_tools_are_off_for_external_agents_and_marked_destructive(client):
    listed = asyncio.run(protocol.handle("personal_calendar", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                                         routes.forwarder(app)))["result"]["tools"]
    change = next(tool for tool in listed if tool["name"] == "draft_calendar_change")
    assert change["annotations"]["readOnlyHint"] is False
    assert change["inputSchema"]["properties"]["events"]["items"]["properties"]["title"]
    refused = client.post("/mcp/personal_calendar", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                                           "params": {"name": "draft_calendar_change", "arguments": ADD}})
    assert refused.json()["error"]["code"] == protocol.NOT_ALLOWED


def test_no_mail_or_form_is_ever_an_mcp_write_tool():
    from skills import registry

    assert {skill.id for skill, _ in registry.draft_api_tools()} == {"personal-calendar", "academic-registration",
                                                                     "timetable-lookup"}
    for skill, tool in registry.draft_api_tools():
        assert tool.drafts and "mail" not in tool.name


def test_hidden_sessions_are_deleted_when_the_call_ends(client, monkeypatch):

    made = client.post("/v1/drafts/personal-calendar/draft_calendar_change", json=ADD, headers=PAGE).json()
    session = made["data"]["draft"]["session_id"]
    assert chat_store.get_state(session).get("pending")
    monkeypatch.setattr(approvals, "WAIT_SECONDS", -60.0)  # the wait is over: the page's next poll sweeps it
    client.get("/v1/mcp/calls", headers=PAGE)
    assert not chat_store.get_state(session).get("pending")
