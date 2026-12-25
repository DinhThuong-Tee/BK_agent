"""Tool ``classes_on`` (skill timetable-lookup). Same result as the app's ``classes_on``
(app/skill_runtime/timetable_lookup/api_tools.py, deprecated): saved_days.answer on the saved calendars in data/.
"""
from __future__ import annotations

from mcp_servers.services.personal_calendar import given_events
from mcp_servers.services.timetable_lookup import saved_days


def run(arguments: dict, context) -> dict:
    when = arguments.get("when", "hôm nay")
    answer = saved_days.answer(when)
    if answer is None:
        return {"found": False, "text": f"Chưa hiểu khoảng ngày «{when}». Cú pháp: {saved_days.USAGE}."}
    text, status, *_ = answer
    return {"found": status == "done", "text": text}


def run_outside(arguments: dict, context) -> dict:
    """For an agent outside the app: the classes it sent, nothing saved here (DECISIONS.md D32)."""
    text, status = saved_days.answer_for(given_events.events(arguments["events"]), arguments.get("when", "hôm nay"))
    return {"found": status == "done", "text": text}
