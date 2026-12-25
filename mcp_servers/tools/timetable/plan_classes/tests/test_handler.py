"""Tool plan_classes: pinned results of the old code (characterization), and the new handler equal to it on every
course list, term and wish; what the old code refused (ToolRetry) is INVALID_INPUT here with the same words."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.core.skills.api import ToolRetry
from mcp_servers.core.config import Config
from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.core.registry import load
from mcp_servers.tests.timetable_cases import use_timetable
from mcp_servers.tools.timetable.plan_classes import handler
from app.skill_runtime.academic_registration import api_tools

CONTEXT = SimpleNamespace(config=Config())
CASES = [
    {"course_codes": ["IT1110"]},
    {"course_codes": ["IT1110", "MI1114"]},
    {"course_codes": ["it1110", "MI1114", "IT1110"]},
    {"course_codes": ["IT1110"], "semester": "20261"},
    {"course_codes": ["IT1110"], "semester": " 20261 "},
    {"course_codes": ["IT1110"], "semester": "20262"},
    {"course_codes": ["IT1110", "MI1114"], "wishes": "tránh sáng thứ 3, học buổi chiều"},
    {"course_codes": ["IT1110"], "cohort": "K68"},
    {"course_codes": ["ZZ9999"]},
    {"course_codes": ["IT1110"], "semester": "2026x"},
    {"course_codes": ["IT 1110!"]},
]


def old(arguments: dict) -> dict:
    try:
        return api_tools.plan_classes(api_tools.Courses(**arguments))
    except ToolRetry as refused:
        return {"refused": str(refused)}


def new(arguments: dict) -> dict:
    try:
        return handler.run(arguments, CONTEXT)
    except ToolError as refused:
        assert refused.code is ErrorCode.INVALID_INPUT
        return {"refused": refused.message}


def test_characterization_of_the_old_code(monkeypatch) -> None:
    use_timetable(monkeypatch)
    one = old({"course_codes": ["IT1110", "MI1114"]})
    assert one["found"] is True and one["text"].startswith("Phương án 1:") and "710001" in one["text"]
    assert old({"course_codes": ["ZZ9999"]})["found"] is False
    assert old({"course_codes": ["IT1110"], "semester": "2026x"})["refused"].startswith("Kỳ «2026x» không hợp lệ.")


@pytest.mark.parametrize("with_file", [True, False])
@pytest.mark.parametrize("arguments", CASES)
def test_same_result_as_the_old_code(monkeypatch, arguments, with_file) -> None:
    use_timetable(monkeypatch, with_file=with_file)
    assert new(arguments) == old(arguments)


@pytest.mark.parametrize("arguments", [{}, {"course_codes": []}, {"course_codes": ["IT1110"] * 13},
                                       {"course_codes": ["IT1110"] * 12}, {"course_codes": "IT1110"},
                                       {"course_codes": ["IT1110"], "semester": "x" * 11},
                                       {"course_codes": ["IT1110"], "cohort": "x" * 41},
                                       {"course_codes": ["IT1110"], "wishes": "x" * 301},
                                       {"course_codes": ["IT1110"], "wishes": "x" * 300},
                                       {"course_codes": ["IT1110"], "other": 1}])
def test_input_accepted_or_refused_like_the_old_code(arguments) -> None:
    try:
        api_tools.Courses(**arguments)
        old_accepts = True
    except ValidationError:
        old_accepts = False
    errors = list(load(Config()).get("plan_classes").inside.input_validator.iter_errors(arguments))
    assert old_accepts == (not errors)
