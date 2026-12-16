"""Tool ``upcoming_deadlines`` (skill study-profile). Same result as the app's ``upcoming_deadlines``
(app/skill_runtime/study_profile/api_tools.py, deprecated): the saved deadlines due from now to ``DEADLINE_DAYS`` ahead.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from app.core.clock import LOCAL_TZ
from mcp_servers.services.study_profile import private_graph
from mcp_servers.services.study_profile.schedule_times import readable_occurrences

DEADLINE_DAYS = 3


def now() -> datetime:
    return datetime.now(LOCAL_TZ)


def run(arguments: dict, context) -> dict:
    start = now()
    found = []
    for event in private_graph.schedule():
        if event.get("event_kind") != "deadline":
            continue
        for when, _ in readable_occurrences(event, start, start + timedelta(days=DEADLINE_DAYS)):
            found.append({"title": event.get("title", ""), "due": when.isoformat(timespec="minutes")})
    found.sort(key=lambda item: item["due"])
    text = "\n".join(f"- {item['due']}: {item['title']}" for item in found) or f"Không có hạn nào trong {DEADLINE_DAYS} ngày tới."
    return {"deadlines": found, "text": text}
