"""Tool reminder_channels (runs: app): the app says what is connected; no arguments."""
from __future__ import annotations

import json

from mcp_servers.tests.app_tools import executor, read

DATA = {"google_calendar_connected": False, "telegram_connected": True, "truncated": False, "text": "Google Calendar: …",
        "upcoming_reminders": [{"title": "Họp", "next_start": "2026-12-20T14:00+07:00", "on_google": False}]}


def test_the_apps_answer_is_the_result() -> None:
    run, seen = executor(read(DATA))
    outcome = run.call("reminder_channels", {})
    assert outcome.error is None and outcome.structured == DATA
    assert seen[0].url.path == "/v1/tools/personal-calendar/reminder_channels" and json.loads(seen[0].content) == {}


def test_arguments_are_refused_before_the_app_is_called() -> None:
    run, seen = executor(read(DATA))
    assert run.call("reminder_channels", {"google": True}).error.code.value == "INVALID_INPUT" and seen == []
