"""Tool read_schedule (runs: app): the app's /v1/tools answer is the result; the range is checked first, with the
app's words; the schema takes what the app's model takes. tests/core/test_mcp_server_forward.py runs it against the
real app."""
from __future__ import annotations

import json

import pytest

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.tests.app_tools import executor, read

DATA = {"events": [{"title": "Họp", "start": "2026-12-20T14:00:00+07:00", "end": "2026-12-20T15:00:00+07:00"}],
        "truncated": False, "coverage": "Chỉ đối chiếu lịch trường/cá nhân đã lưu trên máy.", "text": "Lịch đã đọc: …"}


def test_the_apps_reading_is_the_result() -> None:
    run, seen = executor(read(DATA))
    arguments = {"from_day": "2026-12-20", "to_day": "2026-12-26", "scope": "all"}
    outcome = run.call("read_schedule", arguments)
    assert outcome.error is None and outcome.structured == DATA
    assert seen[0].url.path == "/v1/tools/personal-calendar/read_schedule" and json.loads(seen[0].content) == arguments
    assert seen[0].extensions["timeout"]["read"] == 55


@pytest.mark.parametrize("arguments, words", [
    ({"from_day": "2026-12-20", "to_day": "2026-12-19"}, "Khoảng tìm lịch phải từ 1 đến 31 ngày."),
    ({"from_day": "2026-12-01", "to_day": "2027-01-01"}, "Khoảng tìm lịch phải từ 1 đến 31 ngày."),
    ({"from_day": "2026-02-30", "to_day": "2026-03-01"}, "Ngày phải là YYYY-MM-DD có thật."),
])
def test_a_bad_range_is_refused_with_the_apps_words_before_it_is_called(arguments, words) -> None:
    run, seen = executor(read(DATA))
    outcome = run.call("read_schedule", arguments)
    assert outcome.error.code.value == "INVALID_INPUT" and outcome.error.message == words and seen == []


@pytest.mark.parametrize("arguments", [
    {}, {"from_day": "2026-12-20"}, {"from_day": "20/12/2026", "to_day": "2026-12-21"},
    {"from_day": "2026-12-20", "to_day": "2026-12-21", "scope": "google"},
    {"from_day": "2026-12-20", "to_day": "2026-12-21", "other": 1},
])
def test_bad_arguments_are_refused_by_the_schema_and_the_old_model(arguments) -> None:
    from app.skill_runtime.personal_calendar.agent_tools import DateRange

    run, seen = executor(read(DATA))
    assert run.call("read_schedule", arguments).error.code.value == "INVALID_INPUT" and seen == []
    with pytest.raises(ValueError):
        DateRange(**arguments)


@pytest.mark.parametrize("arguments", [
    {"from_day": "2026-12-20", "to_day": "2026-12-20"}, {"from_day": "2026-12-01", "to_day": "2026-12-31", "scope": "local"},
])
def test_good_arguments_are_accepted_like_the_old_model(arguments) -> None:
    from app.skill_runtime.personal_calendar.agent_tools import DateRange

    DateRange(**arguments)
    assert not list(load(Config()).get("read_schedule").inside.input_validator.iter_errors(arguments))
