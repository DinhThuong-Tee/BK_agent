"""Tool upcoming_deadlines: pinned results of the old code (characterization), and the new handler equal to it; it
takes no argument, like the old code."""
from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.tests.timetable_cases import use_profile
from mcp_servers.tools.profile.upcoming_deadlines import handler
from app.skill_runtime.study_profile import api_tools

CONTEXT = SimpleNamespace(config=Config())


def old() -> dict:
    return api_tools.upcoming_deadlines(api_tools.NoArguments())


def test_characterization_of_the_old_code() -> None:
    assert old() == {"deadlines": [], "text": "Không có hạn nào trong 3 ngày tới."}
    use_profile()
    found = old()
    assert [item["title"] for item in found["deadlines"]] == ["Nộp báo cáo IT1110"]
    assert found["text"] == f"- {found['deadlines'][0]['due']}: Nộp báo cáo IT1110"


@pytest.mark.parametrize("days", [None, 1, 2.9, 4])
def test_same_result_as_the_old_code(days) -> None:
    if days is not None:
        use_profile(timedelta(days=days))
    assert handler.run({}, CONTEXT) == old()


def test_no_argument_accepted() -> None:
    with pytest.raises(ValidationError):
        api_tools.NoArguments(days=3)
    assert list(load(Config()).get("upcoming_deadlines").inside.input_validator.iter_errors({"days": 3}))
