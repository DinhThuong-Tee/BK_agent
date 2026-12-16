"""Tool ``next_class`` (skill wayfinding). Same result as the app's ``find_next_class``
(app/skill_runtime/wayfinding/api_tools.py, deprecated). It reads the saved calendars in data/ itself (the study
profile graph and the reminder store): both are SQLite files the app also opens; their first open in this process
runs the same multi-process-safe setup as the app's (calendar_schema.migrate takes the write lock first). The code is
mcp_servers/services/wayfinding/next_class.py.
"""
from __future__ import annotations

from mcp_servers.services.wayfinding import next_class

NOTHING = "Chưa có buổi học nào có ghi phòng trong 7 ngày tới trong lịch đã lưu trên máy."


def run(arguments: dict, context) -> dict:
    found = next_class.find()
    if found is None:
        return {"found": False, "text": NOTHING}
    return {"found": True, "title": found.title, "start": found.start.isoformat(timespec="minutes"), "room": found.room,
            "room_known": found.known, "text": f"{found.title}, {found.when}, phòng {found.room}."}
