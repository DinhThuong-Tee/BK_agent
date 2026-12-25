"""Tool draft_calendar_change (runs: app, approval: draft): the arguments go as given to the app's own MCP endpoint,
which drafts and waits for «Cho phép một lần»; the schema takes what the app's model takes and refuses the rest
before the app is called."""
from __future__ import annotations

import json

import pytest

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.tests.app_tools import executor, rpc

ADD = {"operation": "add", "events": [{"title": "Họp nhóm đồ án", "day": "2026-12-20", "start": "14:00", "end": "15:00"}]}


def test_the_arguments_go_as_given_and_the_receipt_comes_back() -> None:
    run, seen = executor(rpc("Đã lưu lịch: Họp nhóm đồ án"))
    outcome = run.call("draft_calendar_change", ADD)
    assert outcome.error is None and outcome.structured == {"text": "Đã lưu lịch: Họp nhóm đồ án"}
    assert seen[0].url.path == "/v1/mcp/server/drafts"
    assert json.loads(seen[0].content)["params"] == {"name": "draft_calendar_change", "arguments": ADD}
    assert seen[0].extensions["timeout"]["read"] == 230


def test_declined_is_permission_denied_and_sent_once() -> None:
    run, seen = executor(rpc("Sinh viên từ chối lời gọi này trên trang MCP của BK-Agent; không có gì được lưu.",
                             failed=True))
    assert run.call("draft_calendar_change", ADD).error.code.value == "PERMISSION_DENIED" and len(seen) == 1


@pytest.mark.parametrize("arguments", [
    {}, {"operation": "move"}, {"operation": "add", "events": ["14:00"]},
    {"operation": "add", "events": [{"title": "Họp", "day": "20/12/2026"}]},
    {"operation": "add", "events": [{"title": "Họp", "start": "25:00"}]},
    {"operation": "add", "events": [{"title": "Họp", "duration_minutes": 0}]},
    {"operation": "add", "events": [{"title": "Họp", "weekdays": [7]}]},
    {"operation": "add", "events": [{"title": "x" * 201}]},
    {"operation": "add", "events": [{"title": "Họp", "reminder_methods": []}]},
    {"operation": "delete", "query": "x" * 201}, {"operation": "delete", "target_index": 0},
    {"operation": "delete", "calendar_provider": "outlook"}, {"operation": "delete", "query": "Họp", "other": 1},
])
def test_bad_arguments_are_refused_before_the_app_is_called(arguments) -> None:
    run, seen = executor(rpc("x"))
    assert run.call("draft_calendar_change", arguments).error.code.value == "INVALID_INPUT" and seen == []


@pytest.mark.parametrize("arguments", [
    ADD, {"operation": "delete", "query": "Họp nhóm", "from_day": "2026-12-20", "to_day": None},
    {"operation": "update", "target_index": 2, "events": [{"start": "15:00", "end": "16:00"}]},
    {"operation": "add", "calendar_provider": "google", "events": [{
        "title": "Giải tích", "day": "2026-12-21", "start": "06:45:00", "duration_minutes": 90, "room": "D9-201",
        "reminder_minutes": 30, "reminder_methods": ["popup", "email"], "notes": "", "category": "study",
        "status": "confirmed", "weekdays": [0, 3], "repeat_until": "2027-01-31", "course_code": "MI1114",
        "class_code": "700001", "periods": "1-3", "event_kind": "class"}]},
    {"operation": "add", "events": [{"title": "Họp", "day": "2026-12-20", "start": "14:00", "room": None,
                                     "category": None, "reminder_minutes": None}]},
])
def test_good_arguments_are_accepted_like_the_old_model(arguments) -> None:
    from app.skill_runtime.personal_calendar.agent_tools import CalendarChange

    CalendarChange(**arguments)
    assert not list(load(Config()).get("draft_calendar_change").inside.input_validator.iter_errors(arguments))
