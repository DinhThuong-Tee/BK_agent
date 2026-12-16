"""Study-profile checks behind registration and calendar tasks, through /v1/chat with receipts and replay.

The switches and trusted handler these tests used to compare against were removed in Phase 2 of
docs/improvement_plan.md; the parity they checked is now the only path.
"""

from datetime import datetime
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app import chat_store
from app.core.tasks import intents as task_intents
from mcp_servers.services.study_profile import private_graph
from mcp_servers.services.study_profile import course_checks
from app.main import app
from app.core.tasks.intent_schema import Intent


SESSION = "33333333-3333-4333-8333-333333333333"
REQUEST = "44444444-4444-4444-8444-444444444444"
TASK_ID = UUID("55555555-5555-4555-8555-555555555555")
NOW = datetime.fromisoformat("2026-10-22T10:00:00+07:00")


def seed_academic(status):
    prerequisite = {"code": "PRE1"}
    if status != "insufficient_data":
        prerequisite["passed"] = status == "met"
    private_graph.parse_and_index_document({
        "facts": [prerequisite, {"code": "TARGET", "credits": 3,
                                 "prerequisites": ["PRE1"]}],
        "semester": "20261", "used_credits": 0, "credit_limit": 24,
    })


def chat_once(question):
    payload = {"question": question, "session_id": SESSION, "request_id": REQUEST}
    client = TestClient(app)
    first = client.post("/v1/chat", json=payload)
    assert first.status_code == 200, first.text
    stored = chat_store.receipt(SESSION, REQUEST)
    replay = client.post("/v1/chat", json=payload)
    assert replay.status_code == 200
    assert replay.json() == first.json()
    assert chat_store.receipt(SESSION, REQUEST) == stored
    return first.json()


@pytest.mark.parametrize("status", ["met", "not_met", "insufficient_data"])
def test_academic_status_and_registration_checklist(tmp_path, status):
    intent = Intent(action="course_register", semester="20261",
                    registrations=[{"course_code": "TARGET"}])
    with patch.object(private_graph, "DB_PATH", tmp_path / "graph.sqlite3"), \
         patch.object(chat_store, "DB_PATH", tmp_path / "chat.sqlite3"), \
         patch.object(chat_store, "postgres_url", return_value=""), \
         patch.object(task_intents, "extract", return_value=intent.model_copy(deep=True)), \
         patch("app.core.tasks.task_agent.uuid4", return_value=TASK_ID), \
         patch("app.core.tasks.task_agent.now_local", return_value=NOW):
        seed_academic(status)
        report = course_checks.academic_check([{"course_code": "TARGET"}], "20261")
        assert report["status"] == status
        assert status != "insufficient_data" or report["missing"]
        response = chat_once("Đăng ký học phần TARGET học kỳ 20261")
    assert {"type": "builtin_skill", "skill_id": "academic-registration"} in response["actions"]
    # The course draft waits for «Cho phép một lần» (ctt-sis is not opened); only known failures from the profile are shown.
    assert response["task_status"] == "awaiting_confirmation"
    assert ("Theo hồ sơ học tập" in response["answer"]) == (status == "not_met")


@pytest.mark.parametrize(("start", "end", "expected"), [
    ("08:30", "09:30", "conflict"),
    ("09:00", "10:00", "clear"),  # Half-open intervals: touching endpoints are free.
])
def test_schedule_status_boundary(tmp_path, start, end, expected):
    existing = {"id": "existing", "title": "Lớp đã biết", "day": "2026-10-26",
                "start": "08:00:00", "end": "09:00:00"}
    proposed = {"id": "proposed", "title": "Họp nhóm", "day": "2026-10-26",
                "start": start + ":00", "end": end + ":00"}
    intent = Intent(action="calendar_add", calendar_provider="telegram", events=[proposed])
    with patch.object(private_graph, "DB_PATH", tmp_path / "graph.sqlite3"), \
         patch.object(chat_store, "DB_PATH", tmp_path / "chat.sqlite3"), \
         patch.object(chat_store, "postgres_url", return_value=""), \
         patch.object(task_intents, "extract", return_value=intent.model_copy(deep=True)), \
         patch("app.core.tasks.task_agent.uuid4", return_value=TASK_ID), \
         patch("app.core.tasks.task_agent.now_local", return_value=NOW), \
         patch("app.skill_runtime.personal_calendar.task_calendar.now_local", return_value=NOW), \
         patch("app.skill_runtime.personal_calendar.task_calendar.telegram_calendar.all_events", return_value=[]):
        private_graph.index_event(existing, "user-confirmed")
        assert private_graph.check_schedule_conflicts([proposed])["status"] == expected
        response = chat_once("Thêm lịch Họp nhóm ngày 26/10 lúc " + start)
    assert {"type": "builtin_skill", "skill_id": "personal-calendar"} in response["actions"]
    if expected == "clear":
        assert "chắc chắn không trùng" not in response["answer"].lower()
        assert "đảm bảo không trùng" not in response["answer"].lower()


def test_missing_schedule_data_is_never_reported_as_clear(tmp_path):
    broken = {"id": "broken", "title": "Thiếu giờ", "day": "2026-10-26", "start": "08:00:00"}
    intent = Intent(action="calendar_add", calendar_provider="telegram", events=[{
        "title": "Họp nhóm", "day": "2026-10-26", "start": "08:00", "end": "09:00",
    }])
    with patch.object(private_graph, "DB_PATH", tmp_path / "graph.sqlite3"), \
         patch.object(chat_store, "DB_PATH", tmp_path / "chat.sqlite3"), \
         patch.object(chat_store, "postgres_url", return_value=""), \
         patch.object(task_intents, "extract", return_value=intent.model_copy(deep=True)), \
         patch("app.core.tasks.task_agent.uuid4", return_value=TASK_ID), \
         patch("app.core.tasks.task_agent.now_local", return_value=NOW), \
         patch("app.skill_runtime.personal_calendar.task_calendar.now_local", return_value=NOW):
        report = private_graph.check_schedule_conflicts([broken])
        assert report["status"] == "insufficient_data"
        assert report["missing"]
        with patch.object(private_graph, "check_schedule_conflicts", return_value=report):
            response = chat_once("Thêm lịch Họp nhóm ngày 26/10 lúc 08:00")
    assert response["task_status"] == "needs_information"
    assert "Chưa đủ dữ liệu" in response["answer"]
    assert {"type": "builtin_skill", "skill_id": "personal-calendar"} in response["actions"]
