"""Tool ``compare_timetable`` (skill timetable-lookup). Same result as the app's ``compare_timetable``
(skills/timetable_lookup/scripts/api_tools.py, deprecated): compare.answer, the saved classes against the term's file.
"""
from __future__ import annotations

from skills.timetable_lookup.scripts import compare


def run(arguments: dict, context) -> dict:
    text, status = compare.answer("", arguments.get("semester", "").strip() or None)
    return {"found": status == "done", "text": text}
