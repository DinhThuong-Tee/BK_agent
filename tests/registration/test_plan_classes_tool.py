"""The ``plan_classes`` API / MCP tool (docs/mcp_plan.md M2): the registration's own planning code
(``class_table.plan_with_wishes``) on the semester's timetable file, read only."""
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.skill_runtime.academic_registration import api_tools
from tests.registration.test_registration_options import AFTERNOON, MORNING, row, table

PAGE = {"Origin": "http://127.0.0.1:8000"}
ROWS = table(row("100001", "AC1000", "7", MORNING), row("100002", "AC1000", "7", AFTERNOON, "40"),
             row("200001", "AC2000", "3", MORNING))


def plan(body, rows=ROWS):
    with patch.object(api_tools.timetable, "load", return_value=(rows, "tkb.xlsx")), \
         patch.object(api_tools.timetable, "missing_term_note", return_value=None):
        return TestClient(app).post("/v1/tools/academic-registration/plan_classes", json=body, headers=PAGE)


def test_options_follow_the_wishes_and_draft_nothing():
    answer = plan({"course_codes": ["ac1000", "AC2000"], "wishes": "tránh sáng thứ 7"})
    assert answer.status_code == 200, answer.text
    data = answer.json()["data"]
    assert data["found"] is True
    assert [[entry["class_code"] for entry in option] for option in data["options"]] == [["100002", "200001"]]
    assert "Đã tránh: sáng T7." in data["notes"]
    assert "chưa đăng ký gì" in data["text"] and "| 100002 |" in data["text"]


def test_missing_timetable_and_bad_input():
    missing = plan({"course_codes": ["IT9999"]}).json()["data"]
    assert missing["found"] is False and "gửi vào khung chat" in missing["text"] and "data/tkb" not in missing["text"]
    assert plan({"course_codes": ["AC1000"], "semester": "abc"}).status_code == 409
    assert plan({"course_codes": []}).status_code == 422


def test_registration_draft_uses_the_same_notes():
    planned, notes = api_tools.class_table.plan_with_wishes(["AC1000"], ROWS, (), {"avoid": [("T7", "S")], "prefer": "C"})
    assert [entry["class_code"] for entry in planned["selection"]] == ["100002"]
    assert notes == ["Ưu tiên lớp buổi chiều.", "Đã tránh: sáng T7."]
