"""The M1 read tools (docs/mcp_plan.md): each skill's API tool runs its real code on the test's empty data, and the
MCP server mcp_servers runs the app's tools for the app's agent without approval (đợt 2: the old built-in servers
of mcp_servers/<server>/ are gone)."""
import json

import pytest
from fastapi.testclient import TestClient

from app.core.mcp import approvals, server_link
from app.main import app

PAGE = {"Origin": "http://127.0.0.1:8000"}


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


@pytest.mark.parametrize("tool,arguments,expect", [
    ("list_skills", {}, "student-qa"),
    ("school_week", {"day": "2026-12-11"}, "2026-2027"),
    ("read_memory", {}, "stores"),
    ("list_projects", {}, "["),
    ("list_request_templates", {}, "templates"),
    ("export_ics", {}, "BEGIN:VCALENDAR"),
])
def test_these_tools_run_on_mcp_servers_for_the_app_agent_without_approval(tool, arguments, expect):
    """The app's own agent calls the MCP server mcp_servers (in this process, tests/conftest.py) with its key, whatever
    the group's switch; until đợt 2 these were tools of the old built-in servers at /mcp/<server> (D30)."""
    answer = server_link.call(tool, arguments)
    assert answer["failed"] is False, answer
    assert expect in json.dumps(answer["data"], ensure_ascii=False)
    assert approvals.waiting() == []


def test_outside_agents_reach_only_switched_on_sub_servers():
    """Without the app's key a call is an outside agent's: every sub-server starts off (S13), ping is always callable;
    a sub-server the student switches on (the test's copy of servers.yaml) lets its tools in, the others stay off."""
    outside = server_link._state["client"]
    assert outside.post("/tools/ping", json={}).status_code == 200
    assert outside.post("/tools/school_week", json={}).status_code == 403
    server_link.set_switch("system", True)
    assert outside.post("/tools/school_week", json={}).status_code == 200
    refused = outside.post("/tools/read_memory", json={})
    assert refused.status_code == 403 and refused.json()["error"]["error_code"] == "PERMISSION_DENIED"
