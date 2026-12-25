"""Tool find_free_slots (runs: app): the app computes the slots; the range and the window are checked first, with the
app's words; the schema takes what the app's model takes."""
from __future__ import annotations

import json

import pytest

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.tests.app_tools import executor, read

DATA = {"slots": [{"slot_id": "s1", "day": "2026-12-20", "start": "08:00", "end": "09:30"}],
        "coverage": "Chỉ đối chiếu lịch trường/cá nhân đã lưu trên máy.", "text": "Các khoảng trống dự kiến: …"}
GOOD = {"from_day": "2026-12-20", "to_day": "2026-12-26", "duration_minutes": 90}


def test_the_apps_slots_are_the_result() -> None:
    run, seen = executor(read(DATA))
    arguments = {**GOOD, "window_start": "13:00", "window_end": "18:00", "weekdays": [0, 2]}
    outcome = run.call("find_free_slots", arguments)
    assert outcome.error is None and outcome.structured == DATA
    assert seen[0].url.path == "/v1/tools/personal-calendar/find_free_slots" and json.loads(seen[0].content) == arguments


@pytest.mark.parametrize("arguments, words", [
    ({**GOOD, "to_day": "2027-01-30"}, "Khoảng tìm lịch phải từ 1 đến 31 ngày."),
    ({**GOOD, "window_start": "18:00", "window_end": "13:00"}, "Khung tìm giờ trống phải kết thúc trong cùng ngày."),
    ({**GOOD, "window_start": "22:00"}, "Khung tìm giờ trống phải kết thúc trong cùng ngày."),
    ({**GOOD, "max_minutes_per_day": 180}, "max_minutes_per_day chỉ dùng với strategy=spread."),
    ({**GOOD, "strategy": "spread", "max_minutes_per_day": 60}, "max_minutes_per_day phải từ duration_minutes trở lên."),
])
def test_what_the_app_refuses_is_refused_first(arguments, words) -> None:
    run, seen = executor(read(DATA))
    outcome = run.call("find_free_slots", arguments)
    assert outcome.error.code.value == "INVALID_INPUT" and outcome.error.message == words and seen == []


@pytest.mark.parametrize("arguments", [
    {**GOOD, "duration_minutes": 0}, {**GOOD, "duration_minutes": 721}, {**GOOD, "weekdays": [7]},
    {**GOOD, "weekdays": [0] * 8}, {**GOOD, "window_start": "08:00:30"}, {**GOOD, "window_end": "24:00"},
    {"from_day": "2026-12-20", "to_day": "2026-12-21"}, {**GOOD, "slot": "x"},
    {**GOOD, "strategy": "latest"},
])
def test_bad_arguments_are_refused_by_the_schema_and_the_old_model(arguments) -> None:
    from app.skill_runtime.personal_calendar.agent_tools import FreeSlots

    run, seen = executor(read(DATA))
    assert run.call("find_free_slots", arguments).error.code.value == "INVALID_INPUT" and seen == []
    with pytest.raises(ValueError):
        FreeSlots(**arguments)


@pytest.mark.parametrize("arguments", [
    GOOD, {**GOOD, "scope": "all", "window_start": "07:30", "window_end": "21:00", "weekdays": [5, 6]},
    {**GOOD, "strategy": "earliest"}, {**GOOD, "strategy": "spread", "max_minutes_per_day": 180},
    {**GOOD, "duration_minutes": 720, "window_start": "00:00", "window_end": "23:59"},
])
def test_good_arguments_are_accepted_like_the_old_model(arguments) -> None:
    from app.skill_runtime.personal_calendar.agent_tools import FreeSlots

    FreeSlots(**arguments)
    assert not list(load(Config()).get("find_free_slots").inside.input_validator.iter_errors(arguments))
