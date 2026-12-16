"""Tool export_ics (runs: app): the app's .ics file is the text; a read, so a failed GET is tried again."""
from __future__ import annotations

import httpx

from mcp_servers.tests.app_tools import executor

ICS = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:a@bk-agent.local\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"


def ics(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, text=ICS, headers={"content-type": "text/calendar; charset=utf-8"})


def test_the_file_is_the_text_and_its_events_are_counted() -> None:
    run, seen = executor(ics)
    outcome = run.call("export_ics", {})
    assert outcome.error is None and outcome.structured == {"text": ICS, "events": 1}
    assert seen[0].method == "GET" and seen[0].url.path == "/v1/calendar/classes.ics"


def test_a_failed_read_is_tried_again() -> None:
    answers = iter([httpx.Response(503, text="busy"), ics(None)])
    run, seen = executor(lambda request: next(answers))
    assert run.call("export_ics", {}).structured["events"] == 1 and len(seen) == 2


def test_an_answer_that_is_not_a_calendar_is_upstream_error() -> None:
    run, _ = executor(lambda request: httpx.Response(200, text="<html></html>", headers={"content-type": "text/html"}))
    assert run.call("export_ics", {}).error.code.value == "UPSTREAM_ERROR"


def test_arguments_are_refused_before_the_app_is_called() -> None:
    run, seen = executor(ics)
    assert run.call("export_ics", {"week": 1}).error.code.value == "INVALID_INPUT" and seen == []
