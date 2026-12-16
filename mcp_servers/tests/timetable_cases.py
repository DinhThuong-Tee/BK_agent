"""Inputs shared by the study-profile and timetable-lookup tools' tests (characterization, bước 4b of
docs/mcp_server_plan.md): each tool's test checks that the old code and the new handler give the same result on them.

- ``use_profile``: a study profile (courses, a grade, a credit limit, a deadline tomorrow) written into the temporary
  private graph of tools/conftest.py, the way tests/registration/test_review_group_a.py writes one.
- ``use_timetable``: a timetable file TKB_20261.csv in the temporary data/tkb, saved classes, and the clock at NOW, the
  way tests/personal_calendar/test_timetable_compare.py sets them.
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta

from app.core.clock import LOCAL_TZ

NOW = datetime(2026, 11, 17, 8, 0, tzinfo=LOCAL_TZ)  # a Tuesday of week 11 of 2026-2027
HEADER = ["Kỳ", "Mã_lớp", "Mã_lớp_kèm", "Mã_HP", "Tên_HP", "Ghi_chú", "Thứ", "Thời_gian", "BĐ", "KT", "Kíp", "Tuần",
          "Phòng", "Cần_TN", "SLĐK", "SL_Max", "Trạng_thái", "Loại_lớp"]
TUESDAYS = ["RRULE:FREQ=WEEKLY;BYDAY=TU;UNTIL=20261229T165959Z"]

GRAPH_QUERIES = ["", "IT1110", "it 1110", "it-1110", "điểm, tín chỉ, môn đã học", "XX9999", "IT1110 MI1114",
                 "MI1114 IT1110 IT1110"]
REGISTRATIONS = [(["IT1110"], "20261"), (["IT1110"], ""), (["IT2000"], "20261"), (["IT1110", "MI1114"], "20261"),
                 (["it1110"], "20261"), (["ZZ0000"], ""), (["IT1110", "IT2000", "MI1114"], "20261")]
WHENS = ["hôm nay", "mai", "tuần này", "tuần sau", "tuần 12", "17/11", "18/11", "tuần 99", "học gì", "hôm qua",
         "32/13"]
QUERIES = ["700001", "IT1110", "IT1110 thứ 3", "IT1110 chiều", "IT1110 20261", "IT1110 20262", "700009", "MI9999",
           "học gì", "đối chiếu", "hôm nay", "700001 700002"]
SEMESTERS = ["", "20261", " 20261 ", "20262"]


def row(code, course, day="3", clock="0645-0910", room="TC-208", weeks="2-9,11-18", status="Điều chỉnh ĐK"):
    return ["20261", code, code, course, "Học phần", "", day, clock, "1", "3", "Sáng", weeks, room, "NULL", "10", "50",
            status, "LT"]


def saved(code, course="IT1110", room="TC-208", start="06:45:00", end="09:10:00", notes="Tuần học: 2-9,11-18"):
    return {"id": code, "title": f"Học {course} LT lớp {code}", "room": room, "day": "2026-09-08", "start": start,
            "end": end, "recurrence": TUESDAYS, "event_kind": "class", "category": "study", "class_code": code,
            "notes": notes}


def use_timetable(monkeypatch, with_classes: bool = True, with_file: bool = True) -> None:
    from mcp_servers.services.academic_registration import timetable
    from mcp_servers.services.timetable_lookup import compare, lookup, saved_days
    from mcp_servers.services.wayfinding import next_class

    for module in (compare, lookup, saved_days, next_class):
        monkeypatch.setattr(module, "now_local", lambda: NOW)
    events = [saved("700001", room="D9-105"), saved("700002"), saved("700004"),
              {"id": "x", "title": "Họp CLB", "day": "2026-11-17", "start": "19:00:00", "end": "20:00:00"}]
    monkeypatch.setattr(next_class, "_events", lambda: list(events) if with_classes else [])
    file = timetable.FOLDER / "TKB_20261.csv"
    file.unlink(missing_ok=True)
    if with_file:
        timetable.FOLDER.mkdir(parents=True, exist_ok=True)
        with file.open("w", encoding="utf-8", newline="") as handle:
            csv.writer(handle).writerows([HEADER, row("700001", "IT1110"), row("700002", "IT1110", clock="0920-1145"),
                                          row("700003", "IT1110", day="5", room="D3-5 301"),
                                          row("700004", "IT1110", status="Hủy lớp"),
                                          row("710001", "MI1114", day="4", clock="1230-1455", room="C7-204")])
    timetable._cache.clear()


def use_profile(deadline_in: timedelta = timedelta(days=1)) -> None:
    from mcp_servers.services.study_profile import private_graph

    private_graph.parse_and_index_document({
        "facts": [{"code": "IT1110", "credits": 4, "prerequisites": []},
                  {"code": "MI1114", "credits": 3, "prerequisites": [], "grade": "F"},
                  {"code": "IT2000", "credits": 3, "prerequisites": ["IT1110"]}],
        "events": [], "semester": "20261", "credit_limit": 6, "used_credits": 0})
    due = datetime.now(LOCAL_TZ) + deadline_in
    for index, (title, when) in enumerate([("Nộp báo cáo IT1110", due), ("Nộp đồ án cũ", due - timedelta(days=30)),
                                           ("Nộp bài xa", due + timedelta(days=30))]):
        when = when.replace(hour=min(when.hour, 22))  # the end, 30 minutes later, stays on the same day
        private_graph.index_event({"id": f"d{index}", "title": title, "day": when.date().isoformat(),
                                   "start": when.strftime("%H:%M:00"),
                                   "end": (when + timedelta(minutes=30)).strftime("%H:%M:00"),
                                   "event_kind": "deadline", "category": "study"})
