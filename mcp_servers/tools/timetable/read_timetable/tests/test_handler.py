"""Tool read_timetable: pinned results of the old code (the app's agent tool, characterization), and the new handler
equal to it on every query, with and without a timetable file, accepted or refused the same way."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.tests.timetable_cases import QUERIES, use_timetable
from mcp_servers.tools.timetable.read_timetable import handler
from app.skill_runtime.timetable_lookup import agent_tools

CONTEXT = SimpleNamespace(config=Config())


def old(arguments: dict) -> dict:
    return agent_tools.run(agent_tools.TimetableQuery(**arguments))


def test_characterization_of_the_old_code(monkeypatch) -> None:
    use_timetable(monkeypatch)
    one = old({"query": "700003"})
    assert one["found"] is True and "D3-5 301" in one["text"]
    assert old({"query": "MI9999"})["found"] is False
    use_timetable(monkeypatch, with_file=False)
    assert old({"query": "IT1110"})["found"] is False


@pytest.mark.parametrize("with_file", [True, False])
@pytest.mark.parametrize("query", QUERIES)
def test_same_result_as_the_old_code(monkeypatch, query, with_file) -> None:
    use_timetable(monkeypatch, with_file=with_file)
    assert handler.run({"query": query}, CONTEXT) == old({"query": query})


@pytest.mark.parametrize("arguments", [{}, {"query": ""}, {"query": "x" * 201}, {"query": "x" * 200}, {"query": 7},
                                       {"query": "IT1110", "other": 1}])
def test_input_accepted_or_refused_like_the_old_code(arguments) -> None:
    try:
        agent_tools.TimetableQuery(**arguments)
        old_accepts = True
    except ValidationError:
        old_accepts = False
    errors = list(load(Config()).get("read_timetable").inside.input_validator.iter_errors(arguments))
    assert old_accepts == (not errors)
