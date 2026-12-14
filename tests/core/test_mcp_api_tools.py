"""The M1 read tools (docs/mcp_plan.md): each skill's API tool runs its real code on the test's empty data, and the
hand-written YAML tools of mcp_servers/ forward to GET routes of the app without approval."""
import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.mcp import approvals, catalog, protocol, routes
from app.main import app

PAGE = {"Origin": "http://127.0.0.1:8000"}
REPO_SERVERS = Path(__file__).resolve().parents[2] / "mcp_servers"


@pytest.fixture
def client():
    return TestClient(app)


def call(client, path, body):
    answer = client.post(path, json=body, headers=PAGE)
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_school_week_of_a_given_day(client):
    data = call(client, "/v1/tools/core/school_week", {"day": "2026-12-11"})["data"]
    assert data["found"] is True and data["day"] == "2026-12-11" and data["school_year"] == "2026-2027"
    assert isinstance(data["week"], int)
    assert client.post("/v1/tools/core/school_week", json={"day": "11/12"}, headers=PAGE).status_code == 422


def test_wayfinding_tools(client):
    place = call(client, "/v1/tools/wayfinding/find_place", {"text": "D9"})["data"]
    assert place["found"] is True and place["lat"] and place["lon"]
    assert call(client, "/v1/tools/wayfinding/find_place", {"text": "xyzxyz"})["data"]["found"] is False
    asks = call(client, "/v1/tools/wayfinding/get_directions", {"destination": "D9"})
    assert asks["data"]["found"] is False and "đứng ở đâu" in asks["text"]
    route = call(client, "/v1/tools/wayfinding/get_directions", {"destination": "D9", "origin": "cổng Parabol"})
    assert "google.com/maps" in route["text"]
    assert call(client, "/v1/tools/wayfinding/next_class", {})["data"]["found"] is False  # no saved class


def test_timetable_tools_on_empty_data(client):
    assert call(client, "/v1/tools/timetable-lookup/classes_on", {})["data"]["found"] is False
    unclear = call(client, "/v1/tools/timetable-lookup/classes_on", {"when": "linh tinh abc"})
    assert unclear["data"]["found"] is False and "Chưa hiểu" in unclear["text"]
    assert call(client, "/v1/tools/timetable-lookup/compare_timetable", {})["data"]["found"] is False


def test_study_profile_tools_on_empty_graph(client):
    check = call(client, "/v1/tools/study-profile/check_registration", {"course_codes": ["IT3080"]})["data"]
    assert check["status"] == "insufficient_data" and check["missing"]
    assert client.post("/v1/tools/study-profile/check_registration", json={"course_codes": []},
                       headers=PAGE).status_code == 422
    assert call(client, "/v1/tools/study-profile/upcoming_deadlines", {})["data"]["deadlines"] == []


def test_project_search_needs_a_known_project(client):
    answer = client.post("/v1/tools/study-projects/search_project_documents",
                         json={"project_id": "nope", "question": "x"}, headers=PAGE)
    assert answer.status_code == 409 and "list_projects" in answer.json()["detail"]


def test_ocr_refuses_what_is_not_an_image(client):
    answer = client.post("/v1/tools/document-reader/ocr_image", json={"image_base64": "không phải ảnh!!"},
                         headers=PAGE)
    assert answer.status_code == 409


@pytest.mark.parametrize("server,tool,arguments,expect", [
    ("bk_agent", "list_skills", {}, "student-qa"),
    ("bk_agent", "school_week", {"day": "2026-12-11"}, "2026-2027"),
    ("bk_memory", "read_memory", {}, "stores"),
    ("study_projects", "list_projects", {}, "["),
    ("student_requests", "list_request_templates", {}, "templates"),
    ("personal_calendar", "export_ics", {}, "BEGIN:VCALENDAR"),
])
def test_repo_tools_run_for_the_app_agent_without_approval(monkeypatch, server, tool, arguments, expect):
    """In process (the app's own agent, external=False), whatever the server's switch."""
    monkeypatch.setattr(catalog, "MCP_ROOT", REPO_SERVERS)
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}
    result = asyncio.run(protocol.handle(server, body, routes.forwarder(app)))["result"]
    assert result["isError"] is False, result
    assert expect in result["content"][0]["text"]
    assert approvals.waiting() == []


def test_external_agents_reach_only_switched_on_repo_servers(client, monkeypatch):
    monkeypatch.setattr(catalog, "MCP_ROOT", REPO_SERVERS)
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "school_week", "arguments": {}}}
    assert client.post("/mcp/bk_agent", json=body).json()["result"]["isError"] is False
    body["params"] = {"name": "read_memory", "arguments": {}}
    assert client.post("/mcp/bk_memory", json=body).json()["error"]["code"] == protocol.NOT_ALLOWED
