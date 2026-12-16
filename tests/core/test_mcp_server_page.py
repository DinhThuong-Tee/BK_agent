"""The MCP page's view of the MCP server mcp_servers (đợt 2, app/core/mcp/server_page.py): its 37 tools from their
tool.yaml, its state from the server's own /readyz (the in-process server of tests/conftest.py), and the student's
«Cho agent ngoài gọi» switch of each group of tools."""
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.mcp import server_link
from mcp_servers.core import switches
from app.main import app

PAGE = {"Origin": "http://127.0.0.1:8000"}
REPO = Path(__file__).resolve().parents[2] / "mcp_servers"
TOOLS = sorted(path.parent.name for path in (REPO / "tools").glob("*/tool.yaml") if not path.parent.name.startswith("_"))


@pytest.fixture
def servers(tmp_path, monkeypatch):
    """A copy of the repo's switch file (mcp_servers/switches.yaml), so a test may turn a group on."""
    path = tmp_path / "switches.yaml"
    shutil.copyfile(REPO / "switches.yaml", path)
    monkeypatch.setattr(server_link, "SWITCHES", path)
    return path


def test_the_page_lists_every_tool_of_the_server_and_its_state(servers):
    body = TestClient(app).get("/v1/mcp/server", headers=PAGE).json()
    assert len(TOOLS) == 37 and [tool["name"] for tool in body["tools"]] == TOOLS
    assert body["name"] == "mcp_servers" and body["url"] == "http://127.0.0.1:8001/mcp"
    assert body["status"]["running"] is True and body["status"]["served"] == 37 and body["status"]["rejected"] == []
    tools = {tool["name"]: tool for tool in body["tools"]}
    assert tools["get_gpa"]["full_name"] == "mcp__mcp_servers__get_gpa" and tools["get_gpa"]["served"] is True
    assert tools["get_gpa"]["read_only"] and tools["get_gpa"]["group"] == "academic_progress"
    assert tools["draft_registration"]["drafts"] and not tools["draft_registration"]["read_only"]
    assert tools["ping"]["group"] == ""  # no switch: always callable
    groups = {group["name"]: group for group in body["groups"]}
    assert len(groups) == 13 and groups["academic_progress"]["title"] == "Tiến độ học tập"
    assert groups["academic_progress"]["external"] is False and groups["student_qa"]["external"] is True
    assert {tool["group"] for tool in body["tools"]} - {""} == set(groups)


def test_a_server_that_does_not_answer_is_shown_as_not_running(servers, monkeypatch):
    monkeypatch.setattr(server_link, "readiness", lambda: None)
    body = TestClient(app).get("/v1/mcp/server", headers=PAGE).json()
    assert body["status"]["running"] is False and body["status"]["served"] == 0
    assert len(body["tools"]) == 37 and all(tool["served"] is None for tool in body["tools"])


def test_readiness_is_none_when_the_server_is_down(monkeypatch):
    import httpx

    class Down:
        def get(self, *args, **kwargs):
            raise httpx.ConnectError("refused")

    monkeypatch.setattr(server_link, "_client", lambda: Down())
    assert server_link.readiness() is None


def test_a_switch_turns_one_group_on_and_off(servers):
    client = TestClient(app)
    answer = client.put("/v1/mcp/server/switches/academic_progress", json={"external": True}, headers=PAGE)
    assert answer.status_code == 200 and answer.json()["external"] is True
    assert server_link.switch_on("academic_progress") is True
    assert switches.is_on(servers, "academic_progress") is True  # what the server itself reads
    assert servers.read_text(encoding="utf-8").startswith("# «Cho agent ngoài gọi»")  # the comment stays
    body = client.get("/v1/mcp/server", headers=PAGE).json()
    assert next(group for group in body["groups"] if group["name"] == "academic_progress")["external"] is True
    client.put("/v1/mcp/server/switches/academic_progress", json={"external": False}, headers=PAGE)
    assert server_link.switch_on("academic_progress") is False


@pytest.mark.parametrize("group, body, status", [
    ("not_a_group", {"external": True}, 404),
    ("academic_progress", {"external": "yes", "x": 1}, 422),
])
def test_a_bad_switch_request_is_refused(servers, group, body, status):
    answer = TestClient(app).put(f"/v1/mcp/server/switches/{group}", json=body, headers=PAGE)
    assert answer.status_code == status


def test_another_site_cannot_read_or_switch(servers):
    other = {"Origin": "https://evil.example"}
    client = TestClient(app)
    assert client.get("/v1/mcp/server", headers=other).status_code == 403
    assert client.put("/v1/mcp/server/switches/academic_progress", json={"external": True}, headers=other).status_code == 403
    assert server_link.switch_on("academic_progress") is False
