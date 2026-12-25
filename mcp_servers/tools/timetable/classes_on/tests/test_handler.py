"""Tool classes_on: pinned results of the old code (characterization), and the new handler equal to it for every
day or week asked, accepted or refused the same way."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.tests.timetable_cases import WHENS, use_timetable
from mcp_servers.tools.timetable.classes_on import handler
from app.skill_runtime.timetable_lookup import api_tools

CONTEXT = SimpleNamespace(config=Config())


def old(arguments: dict) -> dict:
    return api_tools.classes_on(api_tools.Days(**arguments))


def test_characterization_of_the_old_code(monkeypatch) -> None:
    use_timetable(monkeypatch)
    today = old({})
    assert today["found"] is True and "D9-105" in today["text"]
    assert old({"when": "học gì"})["found"] is False
    assert old({"when": "học gì"})["text"].startswith("Chưa hiểu khoảng ngày «học gì». Cú pháp: ")
    use_timetable(monkeypatch, with_classes=False)
    assert old({})["found"] is False and old({})["text"].startswith("Mình chưa thấy lịch học nào đã lưu trên máy.")


@pytest.mark.parametrize("with_classes", [True, False])
@pytest.mark.parametrize("when", WHENS)
def test_same_result_as_the_old_code(monkeypatch, when, with_classes) -> None:
    use_timetable(monkeypatch, with_classes=with_classes)
    assert handler.run({"when": when}, CONTEXT) == old({"when": when})


def test_default_is_today_like_the_old_code(monkeypatch) -> None:
    use_timetable(monkeypatch)
    assert handler.run({}, CONTEXT) == old({})


@pytest.mark.parametrize("arguments", [{"when": ""}, {"when": "x" * 61}, {"when": "x" * 60}, {"when": 12},
                                       {"when": None}, {"when": "mai", "other": 1}])
def test_input_accepted_or_refused_like_the_old_code(arguments) -> None:
    try:
        api_tools.Days(**arguments)
        old_accepts = True
    except ValidationError:
        old_accepts = False
    errors = list(load(Config()).get("classes_on").inside.input_validator.iter_errors(arguments))
    assert old_accepts == (not errors)
