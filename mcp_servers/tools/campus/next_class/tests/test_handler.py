"""Tool next_class: pinned results of the old code (characterization), and the new handler equal to it on every
saved calendar; it takes no argument, like the old code."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.tests.wayfinding_cases import CALENDARS, use_saved
from mcp_servers.tools.campus.next_class import handler
from app.skill_runtime.wayfinding import api_tools

CONTEXT = SimpleNamespace(config=Config())


def old() -> dict:
    return api_tools.find_next_class(api_tools.NoArguments())


def test_characterization_of_the_old_code(monkeypatch) -> None:
    use_saved(monkeypatch, "unknown_room_first")
    assert old() == {"found": True, "title": "Vật lý 1", "start": "2026-12-03T09:15+07:00", "room": "TC-208",
                     "room_known": True, "text": "Vật lý 1, Thứ Năm 03/12 lúc 09:15, phòng TC-208."}
    use_saved(monkeypatch, "only_unknown")
    assert old()["room_known"] is False
    use_saved(monkeypatch, "past_and_no_room")
    assert old() == {"found": False, "text": "Chưa có buổi học nào có ghi phòng trong 7 ngày tới trong lịch đã lưu trên máy."}


@pytest.mark.parametrize("calendar", sorted(CALENDARS))
def test_same_result_as_the_old_code(monkeypatch, calendar) -> None:
    use_saved(monkeypatch, calendar)
    assert handler.run({}, CONTEXT) == old()


def test_reads_the_real_stores_when_not_patched() -> None:
    """Unpatched, it opens the (temporary, tools/conftest.py) calendar stores and finds nothing in them."""
    assert handler.run({}, CONTEXT) == old() == {"found": False, "text": handler.NOTHING}


def test_no_argument_accepted() -> None:
    with pytest.raises(ValidationError):
        api_tools.NoArguments(day="2026-12-03")
    assert list(load(Config()).get("next_class").inside.input_validator.iter_errors({"day": "2026-12-03"}))
