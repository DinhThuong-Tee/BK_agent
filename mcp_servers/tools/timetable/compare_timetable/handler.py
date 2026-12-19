"""Tool ``compare_timetable`` (skill timetable-lookup). Same result as the app's ``compare_timetable``
(app/skill_runtime/timetable_lookup/api_tools.py, deprecated): compare.answer, the saved classes against the term's file.
"""
from __future__ import annotations

from mcp_servers.services.timetable_lookup import compare


def run(arguments: dict, context) -> dict:
    text, status = compare.answer("", arguments.get("semester", "").strip() or None)
    return {"found": status == "done", "text": text}
