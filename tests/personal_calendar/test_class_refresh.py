"""Bản nháp sửa lịch nhắc của lớp cho khớp file TKB, lưu chỉ sau «Cho phép một lần».

Lệnh «/tkb sửa theo file» đã bỏ (chủ dự án, 2026-12-11): bản nháp giờ là tool ``draft_timetable_file_refresh`` của
vòng agent; test đưa bản nháp của tool qua TaskAgent (``draft_refresh``); bước xác nhận vẫn qua POST /v1/chat."""
import csv
from datetime import datetime
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.core.chat import api as chat_api
from app.core.chat import commands
from app.core.tasks import intents as task_intents
from app.core.tasks import task_agent
from app.core.tasks.helpers import prepare_events
from app.core.tasks.intent_schema import Intent
from app.main import app
from app.schemas import ChatRequest
from app.skill_runtime.academic_registration import task_registration
from mcp_servers.services.academic_registration import timetable
from app.skill_runtime.personal_calendar import telegram_calendar
from app.skill_runtime.personal_calendar.task_calendar import CLASS_REFRESH
from app.skill_runtime.timetable_lookup import task_refresh
from mcp_servers.services.timetable_lookup import compare

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
NOW = datetime(2026, 11, 17, 8, 0, tzinfo=TZ)
HEADER = ["Kỳ", "Mã_lớp", "Mã_lớp_kèm", "Mã_HP", "Tên_HP", "Ghi_chú", "Thứ", "Thời_gian", "BĐ", "KT", "Kíp", "Tuần",
          "Phòng", "Cần_TN", "SLĐK", "SL_Max", "Trạng_thái", "Loại_lớp"]
WEEKS = list(range(2, 10)) + list(range(11, 19))


def row(code, room, clock="0645-0910", weeks="2-9,11-18", status="Điều chỉnh ĐK"):
    return ["20261", code, code, "IT1110", "Tin học đại cương", "", "3", clock, "1", "3", "Sáng", weeks, room, "NULL",
            "10", "50", status, "LT"]


@pytest.fixture
def setup(tmp_path, monkeypatch):
    folder = tmp_path / "tkb"
    folder.mkdir()
    monkeypatch.setattr(timetable, "FOLDER", folder)
    for module in (compare, task_refresh):
        monkeypatch.setattr(module, "now_local", lambda: NOW, raising=False)
    monkeypatch.setattr("app.core.tasks.task_agent.now_local", lambda: NOW)

    def write(*rows):
        with (folder / "TKB_20261.csv").open("w", encoding="utf-8", newline="") as handle:
            csv.writer(handle).writerows([HEADER, *rows])
        timetable._cache.clear()

    def put_in_calendar(*codes):
        classes = [{"class_code": code, "course_code": "IT1110", "kind": "LT", "term": "20261",
                    "meetings": [{"weekday": "T3", "session": "S", "periods": [1, 3], "weeks": WEEKS, "room": "TC-208"}]}
                   for code in codes]
        events, missing = prepare_events(Intent(action="calendar_add",
                                                events=task_registration.registered_class_events(classes)),
                                         str(uuid4()), NOW, reject_past=True, require_repeat_until=True)
        assert not missing
        telegram_calendar.save_events([{**event, "reminder_minutes": 20} for event in events])
    return write, put_in_calendar


def say(http, session, text, **extra):
    response = http.post("/v1/chat", json={"question": text, "session_id": session, "request_id": str(uuid4()), **extra})
    assert response.status_code == 200, response.text
    return response.json()


def draft_refresh(session):
    """The agent loop's draft_timetable_file_refresh, its draft through the TaskAgent as the loop hands it over."""
    from app.skill_runtime.timetable_lookup import agent_tools
    drafted = agent_tools.draft_file_refresh(agent_tools.NoArguments())
    assert drafted.intent == Intent(action="calendar_update", continuation=False, query=CLASS_REFRESH)
    request = ChatRequest(question="sửa lịch học theo file", session_id=session, request_id=str(uuid4()))
    token = task_agent.FORCED_INTENT.set(drafted.intent)
    try:
        result = task_agent.agent.handle(request)
    finally:
        task_agent.FORCED_INTENT.reset(token)
    return result.model_dump(mode="json")


def test_tkb_sua_theo_file_is_no_longer_a_command():
    assert commands.parse("/tkb sửa theo file") is None


def test_a_room_change_is_drafted_and_saved_only_after_the_button(setup):
    write, put_in_calendar = setup
    put_in_calendar("700001", "700002")
    write(row("700001", "D9-105"), row("700002", "TC-208"))
    session = str(uuid4())
    with TestClient(app) as http, patch.object(task_intents, "semantic_extract", side_effect=AssertionError("no model")), \
            patch.object(chat_api, "select_skills", side_effect=AssertionError("no user skill")):
        draft = draft_refresh(session)
        assert draft["task_status"] == "awaiting_confirmation", draft["answer"]
        assert "• Học IT1110 LT lớp 700001: phòng TC-208 → D9-105" in draft["answer"]
        assert "700002" not in draft["answer"]                        # matches the file: not in the draft
        assert {item["room"] for item in telegram_calendar.all_events()} == {"TC-208"}   # nothing written yet
        card = next(action for action in draft["actions"] if action["type"] == "confirm_draft")
        done = say(http, session, "Xác nhận", control="confirm", draft_id=card["draft_id"], draft_hash=card["draft_hash"])
    assert done["task_status"] == "done" and "Đã sửa lịch nhắc của lớp theo file TKB" in done["answer"]
    rooms = {item["class_code"]: item for item in telegram_calendar.all_events()}
    assert rooms["700001"]["room"] == "D9-105" and rooms["700002"]["room"] == "TC-208"
    assert rooms["700001"]["reminder_minutes"] == 20                    # what the student set stays


def test_new_hours_rebuild_the_series_and_a_cancelled_class_is_only_named(setup):
    write, put_in_calendar = setup
    put_in_calendar("700001", "700003")
    write(row("700001", "TC-208", clock="0920-1145"), row("700003", "TC-208", status="Hủy lớp"))
    changes, notes, name = task_refresh.plan(NOW)
    assert name == "TKB_20261.csv" and len(changes) == 1
    after = changes[0]["after"]
    assert (after["start"], after["end"]) == ("09:20:00", "11:45:00")
    assert all("T09:20:00" in start for start in after.get("excluded_starts", []))
    assert notes == ["Học IT1110 LT lớp 700003: không còn trong file hoặc đã hủy; muốn bỏ thì nhắn «xóa lịch Học IT1110 LT lớp 700003»."]


def test_a_reminder_changed_after_the_draft_is_left_alone(setup):
    write, put_in_calendar = setup
    put_in_calendar("700001")
    write(row("700001", "D9-105"))
    session = str(uuid4())
    with TestClient(app) as http, patch.object(task_intents, "semantic_extract", side_effect=AssertionError("no model")):
        draft = draft_refresh(session)
        card = next(action for action in draft["actions"] if action["type"] == "confirm_draft")
        saved = telegram_calendar.all_events()[0]
        telegram_calendar.save_events([{**saved, "room": "C7-201"}], update=True)   # edited meanwhile
        done = say(http, session, "Xác nhận", control="confirm", draft_id=card["draft_id"], draft_hash=card["draft_hash"])
    assert "Không sửa vì lịch đã đổi hoặc bị xóa sau khi lập bản nháp" in done["answer"]
    assert telegram_calendar.all_events()[0]["room"] == "C7-201"


def test_compare_points_to_the_update_in_plain_words():
    assert "Nhắn «sửa lịch học theo file TKB»" in compare.FIX_HINT and "/tkb" not in compare.FIX_HINT
