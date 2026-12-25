"""Tool estimate_progress: pinned results of the old code (characterization), and the new handler equal to it on
every saved profile; it takes no argument, like the old code. The grade table comes from the real corpus (input/,
read only), as in tests/registration/test_readonly_command_skills.py."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.tools.academic.estimate_progress import handler
from app.skill_runtime.academic_progress import agent_tools

CONTEXT = SimpleNamespace(config=Config())
PROFILES = {
    "empty": [],
    "three": [{"code": "IT1110", "grade": "A", "credits": 4}, {"code": "MI1114", "grade": "B+", "credits": 3},
              {"code": "PH1110", "grade": "C", "credits": 2}],
    "failed_and_no_credits": [{"code": "IT1110", "grade": "A", "credits": 3}, {"code": "MI1114", "grade": "F", "credits": 3},
                              {"code": "SSH1111", "grade": "B", "credits": None}],
    "score_only": [{"code": "IT1110", "score": 8.2, "credits": 4}],
}


def use(name: str) -> None:
    from mcp_servers.services.study_profile import private_graph

    if PROFILES[name]:
        private_graph.parse_and_index_document({"facts": PROFILES[name]})


def old() -> dict:
    return agent_tools.run(agent_tools.NoArguments())


def test_characterization_of_the_old_code() -> None:
    assert old()["found"] is False and "chưa tính được CPA" in old()["text"]
    use("three")
    found = old()
    assert found["found"] is True and "**CPA: 3,39**" in found["text"] and "Điều 7" in found["text"]


@pytest.mark.parametrize("name", sorted(PROFILES))
def test_same_result_as_the_old_code(name) -> None:
    use(name)
    assert handler.run({}, CONTEXT) == old()


def test_no_argument_accepted() -> None:
    with pytest.raises(ValidationError):
        agent_tools.NoArguments(semester="20261")
    assert list(load(Config()).get("estimate_progress").inside.input_validator.iter_errors({"semester": "20261"}))
