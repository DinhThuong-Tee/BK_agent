"""Tool read_graph: pinned results of the old code (characterization), and the new handler equal to it (the app's
``run`` with its ``render`` as the text) on every query, accepted or refused the same way."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.tests.timetable_cases import GRAPH_QUERIES, use_profile
from mcp_servers.tools.profile.read_graph import handler
from app.skill_runtime.study_profile import agent_data

CONTEXT = SimpleNamespace(config=Config())


def old(arguments: dict) -> dict:
    result = agent_data.run(agent_data.GraphQuery(**arguments))
    return {**result, "text": agent_data.render(result)}


def test_characterization_of_the_old_code() -> None:
    assert old({}) == {"nodes": [], "truncated": False, "text": "Dữ liệu đồ thị:\n"}
    use_profile()
    narrowed = old({"query": "IT1110"})
    assert {node["id"] for node in narrowed["nodes"]} >= {"course:IT1110"}
    assert "course:MI1114" not in {node["id"] for node in narrowed["nodes"]}
    everything = old({"query": "điểm, tín chỉ"})
    assert {"course:IT1110", "course:MI1114", "course:IT2000"} <= {node["id"] for node in everything["nodes"]}
    assert everything["text"].startswith("Dữ liệu đồ thị:\n• ")


@pytest.mark.parametrize("query", GRAPH_QUERIES)
def test_same_result_as_the_old_code(query) -> None:
    use_profile()
    assert handler.run({"query": query}, CONTEXT) == old({"query": query})


def test_no_query_reads_everything_like_the_old_code() -> None:
    use_profile()
    assert handler.run({}, CONTEXT) == old({})


def test_long_profile_is_cut_at_the_same_place() -> None:
    from mcp_servers.services.study_profile import private_graph

    private_graph.parse_and_index_document({"facts": [{"code": f"IT{1000 + n}", "credits": 2, "prerequisites": []}
                                                      for n in range(40)], "events": []})
    result = handler.run({}, CONTEXT)
    assert result == old({}) and result["truncated"] is True and len(result["nodes"]) == handler.NODE_LIMIT


@pytest.mark.parametrize("arguments", [{"query": "x" * 201}, {"query": 9}, {"query": None}, {"query": ""},
                                       {"other": 1}, {"query": "x" * 200}])
def test_input_accepted_or_refused_like_the_old_code(arguments) -> None:
    try:
        agent_data.GraphQuery(**arguments)
        old_accepts = True
    except ValidationError:
        old_accepts = False
    errors = list(load(Config()).get("read_graph").inside.input_validator.iter_errors(arguments))
    assert old_accepts == (not errors)
