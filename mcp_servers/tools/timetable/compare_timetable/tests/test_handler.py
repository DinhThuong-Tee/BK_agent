"""Tool compare_timetable: pinned results of the old code (characterization), and the new handler equal to it for
every term, with and without a timetable file or saved classes."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.tests.timetable_cases import SEMESTERS, use_timetable
from mcp_servers.tools.timetable.compare_timetable import handler
from app.skill_runtime.timetable_lookup import api_tools

CONTEXT = SimpleNamespace(config=Config())


def old(arguments: dict) -> dict:
    return api_tools.compare_timetable(api_tools.Semester(**arguments))


def test_characterization_of_the_old_code(monkeypatch) -> None:
    use_timetable(monkeypatch)
    found = old({})
    assert found["found"] is True and "**Đối chiếu 3 lớp đã lưu với file TKB kỳ 20261** (file TKB_20261.csv)" in found["text"]
    assert "700004" in found["text"] and "D9-105" in found["text"]


@pytest.mark.parametrize("with_file", [True, False])
@pytest.mark.parametrize("with_classes", [True, False])
@pytest.mark.parametrize("semester", SEMESTERS)
def test_same_result_as_the_old_code(monkeypatch, semester, with_classes, with_file) -> None:
    use_timetable(monkeypatch, with_classes=with_classes, with_file=with_file)
    assert handler.run({"semester": semester}, CONTEXT) == old({"semester": semester})


def test_no_semester_like_the_old_code(monkeypatch) -> None:
    use_timetable(monkeypatch)
    assert handler.run({}, CONTEXT) == old({})


@pytest.mark.parametrize("arguments", [{"semester": "x" * 11}, {"semester": "x" * 10}, {"semester": 20261},
                                       {"semester": None}, {"other": 1}])
def test_input_accepted_or_refused_like_the_old_code(arguments) -> None:
    try:
        api_tools.Semester(**arguments)
        old_accepts = True
    except ValidationError:
        old_accepts = False
    errors = list(load(Config()).get("compare_timetable").inside.input_validator.iter_errors(arguments))
    assert old_accepts == (not errors)
