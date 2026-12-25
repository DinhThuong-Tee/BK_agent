"""Tool ``read_timetable`` (skill timetable-lookup). Same result as the app's ``read_timetable``
(app/skill_runtime/timetable_lookup/agent_tools.py ``run``): lookup.answer on the timetable files in data/tkb. It runs
here, not in the app: it only reads those files, whose parsed rows are cached per process by the file's change time.
"""
from __future__ import annotations

from mcp_servers.services.timetable_lookup import lookup


def run(arguments: dict, context) -> dict:
    text, status = lookup.answer(arguments["query"])
    return {"found": status == "done", "text": text}


def run_outside(arguments: dict, context) -> dict:
    """For an agent outside the app: the university's file only; «hôm nay» or «đối chiếu» would read the student's saved
    classes, so they are not understood (DECISIONS.md D32)."""
    text, status = lookup.answer_from_file(arguments["query"])
    return {"found": status == "done", "text": text}
