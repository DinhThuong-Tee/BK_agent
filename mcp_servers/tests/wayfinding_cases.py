"""Inputs shared by the wayfinding tools' tests (characterization, bước 4 of docs/mcp_server_plan.md): each tool's
test checks that the old code (app/skill_runtime/wayfinding/api_tools.py, deprecated) and the new handler give the
same result on them.

Saved classes for next_class and «lớp tiếp theo» use the format of the stores next_class reads (``day``, ``start``,
``end``, ``room``), put in place by ``use_saved`` the way tests/wayfinding/test_wayfinding.py does.
"""
from __future__ import annotations

from datetime import datetime

from app.core.clock import LOCAL_TZ

PLACES = ["D9", "D3-5 301", "thư viện", "xyzxyz", "cổng Parabol", "C1-102", "Hồ Tiền", " D9 ", "TC-208"]
ROUTES = [("D9", ""), ("D9", "cổng Parabol"), ("lớp tiếp theo", "D9"), ("lớp tiếp theo", ""), ("xyzxyz", "D9"),
          ("D3-5 301", "Tạ Quang Bửu"), ("thư viện", "cổng Trần Đại Nghĩa"), ("C1", "D9"), ("D9", "   ")]
NOW = datetime(2026, 12, 3, 8, 0, tzinfo=LOCAL_TZ)  # a Thursday morning

CALENDARS = {
    "empty": [],
    "class": [("Vật lý 1", "2026-12-03", "09:15", "11:00", "TC-208", "class")],
    "unknown_room_first": [("Họp nhóm", "2026-12-03", "08:30", "09:00", "Online", ""),
                           ("Cà phê", "2026-12-03", "08:45", "09:10", "C1-101", ""),
                           ("Vật lý 1", "2026-12-03", "09:15", "11:00", "TC-208", "class")],
    "only_unknown": [("Thể dục", "2026-12-03", "09:15", "11:00", "Sân Mỹ Đình", "class")],
    "past_and_no_room": [("Đã qua", "2026-12-03", "06:45", "08:15", "C7-204", "class"),
                         ("Họp CLB", "2026-12-03", "08:30", "09:00", "", "")],
}


def use_saved(monkeypatch, name: str) -> None:
    """Calendar ``name`` as the saved events, and the clock at NOW, for next_class."""
    from mcp_servers.services.wayfinding import next_class

    rows = [{"id": f"e{i}", "title": title, "day": day, "start": start, "end": end, "room": room,
             **({"event_kind": kind} if kind else {})}
            for i, (title, day, start, end, room, kind) in enumerate(CALENDARS[name])]
    monkeypatch.setattr(next_class, "_events", lambda: rows)
    monkeypatch.setattr(next_class, "now_local", lambda: NOW)
