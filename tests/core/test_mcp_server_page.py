"""The MCP page's view of the MCP server mcp_servers (app/core/mcp/server_page.py): its 41 tools from their tool.yaml,
grouped by their topic sub-server (mcp_servers/servers.yaml, folders tools/<server>/<tool>/; owner, 2026-12-18), its
state from the server's own /readyz (the in-process server of tests/conftest.py), and the student's «Cho agent ngoài
gọi» switch of each sub-server (data/mcp-switches.json, the test's own)."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.mcp import server_link
from mcp_servers.core import switches
from app.main import app

PAGE = {"Origin": "http://127.0.0.1:8000"}
REPO = Path(__file__).resolve().parents[2] / "mcp_servers"
FOLDERS = {path.parent.name: path.parent.parent.name for path in (REPO / "tools").glob("*/*/tool.yaml")
           if not path.parent.parent.name.startswith("_")}
TOOLS = sorted(FOLDERS)
SERVERS = ["academic", "profile", "timetable", "calendar", "campus", "documents", "files", "system"]


def test_the_page_lists_every_tool_of_the_server_by_sub_server():
    body = TestClient(app).get("/v1/mcp/server", headers=PAGE).json()
    assert len(TOOLS) == 41 and [tool["name"] for tool in body["tools"]] == TOOLS
    assert body["name"] == "mcp_servers" and body["url"] == "http://127.0.0.1:8001/mcp"
    assert body["status"]["running"] is True and body["status"]["served"] == 41 and body["status"]["rejected"] == []
    tools = {tool["name"]: tool for tool in body["tools"]}
    assert tools["get_gpa"]["full_name"] == "mcp__academic__get_gpa" and tools["get_gpa"]["served"] is True
    assert tools["get_gpa"]["read_only"] and tools["get_gpa"]["server"] == "academic"
    assert tools["draft_registration"]["drafts"] and not tools["draft_registration"]["read_only"]
    # What «Xem» shows of a tool: its schemas and limits, as its tool.yaml has them.
    assert tools["draft_registration"]["input_schema"]["properties"]["kind"]["enum"] == ["class", "course"]
    assert tools["get_gpa"]["output_schema"]["required"] == ["text"]
    assert tools["get_gpa"]["timeout_s"] == 300 and tools["get_gpa"]["version"] == "1.0.0"
    assert tools["ping"]["server"] == "system" and tools["ping"]["always"] is True
    assert not any(tool["always"] for name, tool in tools.items() if name != "ping")
    assert all(tool["server"] == FOLDERS[name] and tool["full_name"] == f"mcp__{FOLDERS[name]}__{name}"
               for name, tool in tools.items())
    assert [server["name"] for server in body["servers"]] == SERVERS  # the order of servers.yaml
    academic = body["servers"][0]
    assert academic["title"] == "Điểm và tiến độ học tập" and academic["url"] == "http://127.0.0.1:8001/mcp/academic"
    # Each sub-server starts off (S13).
    assert not any(server["external"] for server in body["servers"])


def test_a_server_that_does_not_answer_is_shown_as_not_running(monkeypatch):
    monkeypatch.setattr(server_link, "readiness", lambda: None)
    body = TestClient(app).get("/v1/mcp/server", headers=PAGE).json()
    assert body["status"]["running"] is False and body["status"]["served"] == 0
    assert len(body["tools"]) == 41 and all(tool["served"] is None for tool in body["tools"])


def test_readiness_is_none_when_the_server_is_down(monkeypatch):
    import httpx

    class Down:
        def get(self, *args, **kwargs):
            raise httpx.ConnectError("refused")

    monkeypatch.setattr(server_link, "_client", lambda: Down())
    assert server_link.readiness() is None


def test_a_switch_turns_one_sub_server_on_and_off():
    client = TestClient(app)
    shipped = server_link.SERVERS.read_bytes()
    answer = client.put("/v1/mcp/server/switches/academic", json={"external": True}, headers=PAGE)
    assert answer.status_code == 200 and answer.json()["external"] is True
    assert server_link.switch_on("academic") is True and server_link.switch_on("calendar") is False
    assert switches.is_on(server_link.SWITCHES, "academic") is True  # what the server itself reads
    assert server_link.SERVERS.read_bytes() == shipped  # the app writes nothing among its own files
    body = client.get("/v1/mcp/server", headers=PAGE).json()
    assert next(server for server in body["servers"] if server["name"] == "academic")["external"] is True
    client.put("/v1/mcp/server/switches/campus", json={"external": True}, headers=PAGE)
    client.put("/v1/mcp/server/switches/academic", json={"external": False}, headers=PAGE)
    assert server_link.switch_on("academic") is False and server_link.switch_on("campus") is True


def test_a_switch_that_cannot_be_saved_says_so_and_stays_off(monkeypatch):
    def full(source, target):
        raise OSError("disk full")

    monkeypatch.setattr(server_link.os, "replace", full)
    answer = TestClient(app).put("/v1/mcp/server/switches/academic", json={"external": True}, headers=PAGE)
    assert answer.status_code == 500 and "Chưa lưu được công tắc" in answer.json()["detail"]
    assert server_link.switch_on("academic") is False


@pytest.mark.parametrize("server, body, status", [
    ("not_a_server", {"external": True}, 404),
    ("academic_progress", {"external": True}, 404),  # an old group's name is no sub-server
    ("academic", {"external": "yes", "x": 1}, 422),
])
def test_a_bad_switch_request_is_refused(server, body, status):
    answer = TestClient(app).put(f"/v1/mcp/server/switches/{server}", json=body, headers=PAGE)
    assert answer.status_code == status


def test_another_site_cannot_read_or_switch():
    other = {"Origin": "https://evil.example"}
    client = TestClient(app)
    assert client.get("/v1/mcp/server", headers=other).status_code == 403
    assert client.put("/v1/mcp/server/switches/academic", json={"external": True}, headers=other).status_code == 403
    assert server_link.switch_on("academic") is False


def test_a_student_server_may_not_take_a_sub_servers_name():
    """The agent names mcp__<server>__<tool> of a sub-server belong to mcp_servers (catalog.create_server)."""
    for name in ("calendar", "mcp_servers"):
        answer = TestClient(app).post("/v1/mcp/servers", json={"name": name, "title": "Lịch"}, headers=PAGE)
        assert answer.status_code in (400, 409, 422) and "server con" in answer.text, (name, answer.text)
