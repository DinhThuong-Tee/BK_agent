"""Tool ``compare_timetable`` (skill timetable-lookup). Same result as the app's ``compare_timetable``
(app/skill_runtime/timetable_lookup/api_tools.py, deprecated): compare.answer, the saved classes against the term's file.
"""
from __future__ import annotations

from mcp_servers.services.personal_calendar import given_events
from mcp_servers.services.timetable_lookup import compare


def run(arguments: dict, context) -> dict:
    text, status = compare.answer("", arguments.get("semester", "").strip() or None)
    return {"found": status == "done", "text": text}


def run_outside(arguments: dict, context) -> dict:
    """For an agent outside the app: the classes it sent against the term's file, nothing saved here (DECISIONS.md D32)."""
    text, status = compare.answer_for(given_events.events(arguments["events"]),
                                      arguments.get("semester", "").strip() or None)
    return {"found": status == "done", "text": text}
