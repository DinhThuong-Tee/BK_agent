"""Tool school_week (runs: local): the same answer as the app's core tool for the same day; bad days refused."""
from __future__ import annotations

from datetime import date

import pytest

from app.core.mcp import core_tools
from mcp_servers.core.config import Config
from mcp_servers.core.executor import Executor
from mcp_servers.core.registry import load


@pytest.fixture
def run():
    executor = Executor(load(Config()), Config())
    yield executor
    executor.close()


@pytest.mark.parametrize("day", ["2026-12-11", "2026-09-02", "2027-01-27", "2020-06-01"])
def test_the_answer_equals_the_apps(run, day) -> None:
    outcome = run.call("school_week", {"day": day})
    assert outcome.error is None
    assert outcome.structured == core_tools.school_week(core_tools.Day(day=date.fromisoformat(day)))


def test_today_by_default(run) -> None:
    for arguments in ({}, {"day": None}):
        assert run.call("school_week", arguments).structured == core_tools.school_week(core_tools.Day())


@pytest.mark.parametrize("arguments", [{"day": "2026-02-30"}, {"day": "11/12/2026"}, {"day": "x"}, {"week": 3}])
def test_bad_days_are_invalid_input(run, arguments) -> None:
    assert run.call("school_week", arguments).error.code.value == "INVALID_INPUT"
