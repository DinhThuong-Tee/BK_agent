"""Tệp lịch học .ics (việc 2 của thứ tự 1 → 3 → 2): các lớp đã lưu, chuỗi hàng tuần với EXDATE như bản sao Google;
yêu cầu xuất (lệnh «/tkb xuất» cũ, đã bỏ ngày 2026-12-11) trả nút tải; trang chỉ tải được từ app trên máy này."""
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.chat import commands
from app.core.tasks.helpers import reply
from app.schemas import ChatResponseOut
from mcp_servers.services.personal_calendar import ics
from app.skill_runtime.personal_calendar import ics_export, telegram_calendar
from mcp_servers.services.study_profile import private_graph
from mcp_servers.services.timetable_lookup import lookup, saved_days

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
NOW = datetime(2026, 10, 1, 9, 0, tzinfo=TZ)
CLASS = {"id": "e1", "title": "Học IT1110 LT+BT lớp 700001", "day": "2026-10-06", "start": "06:45:00",
         "end": "09:10:00", "room": "D9-105", "event_kind": "class", "category": "study", "reminder_minutes": 15,
         "notes": "Tuần học: 2-9,11-18; ghi chú, có dấu phẩy",
         "recurrence": ["RRULE:FREQ=WEEKLY;BYDAY=TU;UNTIL=20261229T165959Z"],
         "excluded_starts": ["2026-11-03T06:45:00+07:00", "2026-11-24T06:45:00+07:00"]}
CLUB = {"id": "e2", "title": "Họp CLB", "day": "2026-10-07", "start": "19:00:00", "end": "20:00:00", "room": "D9-105"}
UNTIMED = {"id": "e3", "title": "Học MI1114", "event_kind": "class", "weekdays": [3]}


def unfolded(text: str) -> list[str]:
    return text.replace("\r\n ", "").split("\r\n")


def test_a_class_is_a_weekly_event_without_the_weeks_off():
    text = ics.calendar_text([CLASS, UNTIMED], NOW)
    assert text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n")
    assert all(len(line.encode("utf-8")) <= 75 for line in text.split("\r\n"))
    lines = unfolded(text)
    assert "DTSTART;TZID=Asia/Ho_Chi_Minh:20261006T064500" in lines
    assert "DTEND;TZID=Asia/Ho_Chi_Minh:20261006T091000" in lines
    assert "RRULE:FREQ=WEEKLY;BYDAY=TU;UNTIL=20261229T165959Z" in lines
    assert "EXDATE;TZID=Asia/Ho_Chi_Minh:20261103T064500,20261124T064500" in lines
    assert "SUMMARY:Học IT1110 LT+BT lớp 700001" in lines and "LOCATION:D9-105" in lines
    assert "DESCRIPTION:Tuần học: 2-9\\,11-18\\; ghi chú\\, có dấu phẩy" in lines
    assert "TRIGGER:-PT15M" in lines and "UID:e1@bk-agent.local" in lines and "DTSTAMP:20261001T020000Z" in lines
    assert lines.count("BEGIN:VEVENT") == 1                       # the class without a day or time is left out


def test_only_classes_are_exported_once_each():
    with patch.object(private_graph, "schedule", return_value=[CLASS, CLUB]), \
            patch.object(telegram_calendar, "all_events", return_value=[CLASS]):
        assert [event["id"] for event in ics.class_events()] == ["e1"]


def test_the_route_gives_an_attachment_to_the_app_only():
    app = FastAPI()
    app.include_router(ics_export.router)
    client = TestClient(app)
    with patch.object(ics, "class_events", return_value=[CLASS]):
        response = client.get(ics.URL)
        refused = client.get(ics.URL, headers={"Origin": "https://evil.example"})
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/calendar")
    assert response.headers["content-disposition"] == 'attachment; filename="lich-hoc.ics"'
    assert "SUMMARY:Học IT1110 LT+BT lớp 700001" in unfolded(response.text)
    assert refused.status_code == 403


def test_tkb_xuat_offers_the_download():
    with patch.object(ics, "class_events", return_value=[CLASS, UNTIMED]):
        text, status, actions = lookup.answer("xuất")
        result = reply(*saved_days.answer("xuất"))
    assert status == "done" and text.startswith("Tệp lịch học gồm 1 lớp")
    assert actions == [{"type": "file_download", "url": "/v1/calendar/classes.ics", "filename": "lich-hoc.ics",
                        "label": "Tải tệp lịch học (.ics)"}]
    assert ChatResponseOut.model_validate(result.model_dump()).actions[0].type == "file_download"
    with patch.object(ics, "class_events", return_value=[UNTIMED]):
        assert lookup.answer("tai file ics")[1] == "needs_information"
    assert commands.parse("/tkb xuất") is None


def test_the_agent_loop_offers_the_download_without_a_draft():
    """export_class_calendar: the same button as «xuất lịch học»; the file stays on this computer, so no card."""
    from app.skill_runtime.timetable_lookup import agent_tools
    with patch.object(ics, "class_events", return_value=[CLASS, UNTIMED]):
        drafted = agent_tools.export_calendar(agent_tools.NoArguments())
    assert drafted.intent is None and drafted.response.task_status == "done"
    assert [action["type"] for action in drafted.response.actions] == ["file_download"]
