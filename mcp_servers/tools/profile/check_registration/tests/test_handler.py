"""Tool check_registration: pinned results of the old code (characterization), and the new handler equal to it on
every course list, accepted or refused the same way."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.tests.timetable_cases import REGISTRATIONS, use_profile
from mcp_servers.tools.profile.check_registration import handler
from app.skill_runtime.study_profile import api_tools

CONTEXT = SimpleNamespace(config=Config())


def old(arguments: dict) -> dict:
    return api_tools.check_registration(api_tools.Registration(**arguments))


def test_characterization_of_the_old_code() -> None:
    empty = old({"course_codes": ["IT1110"], "semester": "20261"})
    assert empty["text"].startswith("Kết quả: ") and empty["status"]
    use_profile()
    over = old({"course_codes": ["IT1110", "IT2000", "MI1114"], "semester": "20261"})
    assert over["credit_limit_exceeded"] is True and "\n- " in over["text"]
    unknown_term = old({"course_codes": ["IT1110"]})
    assert "chưa biết học kỳ" in unknown_term["credit_limit_note"] and "chưa biết học kỳ" in unknown_term["text"]


@pytest.mark.parametrize("codes, semester", REGISTRATIONS)
def test_same_result_as_the_old_code(codes, semester) -> None:
    use_profile()
    arguments = {"course_codes": codes, "semester": semester}
    assert handler.run(arguments, CONTEXT) == old(arguments)


def test_no_semester_like_the_old_code() -> None:
    use_profile()
    assert handler.run({"course_codes": ["IT1110"]}, CONTEXT) == old({"course_codes": ["IT1110"]})


@pytest.mark.parametrize("arguments", [{}, {"course_codes": []}, {"course_codes": ["IT1110"] * 31},
                                       {"course_codes": ["IT1110"] * 30}, {"course_codes": "IT1110"},
                                       {"course_codes": [1]}, {"course_codes": ["IT1110"], "semester": "x" * 11},
                                       {"course_codes": ["IT1110"], "semester": None},
                                       {"course_codes": ["IT1110"], "other": 1}, {"course_codes": [""]}])
def test_input_accepted_or_refused_like_the_old_code(arguments) -> None:
    try:
        api_tools.Registration(**arguments)
        old_accepts = True
    except ValidationError:
        old_accepts = False
    errors = list(load(Config()).get("check_registration").inside.input_validator.iter_errors(arguments))
    assert old_accepts == (not errors)
