"""Tool find_place: pinned results of the old code (characterization), and the new handler equal to it on every
input, accepted or refused the same way."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.tests.wayfinding_cases import PLACES
from mcp_servers.tools.campus.find_place import handler
from app.skill_runtime.wayfinding import api_tools

CONTEXT = SimpleNamespace(config=Config())


def old(arguments: dict) -> dict:
    return api_tools.find_place(api_tools.Place(**arguments))


def test_characterization_of_the_old_code() -> None:
    assert old({"text": "D9"}) == {
        "found": True, "lat": 21.003809, "lon": 105.844157,
        "text": "**tòa D9** Cổng gần nhất là Cổng Trần Đại Nghĩa (khoảng 210 m đường chim bay)."}
    assert old({"text": "D3-5 301"})["text"].startswith("**tòa D3-5, phòng 301 (tầng 3)**")
    assert old({"text": "xyzxyz"}) == {"found": False, "text": "Chưa nhận ra «xyzxyz» trong khu Bách khoa. Mình chỉ chỉ "
                                       "đường đi bộ trong phường Bách Khoa (ranh giới cũ: khuôn viên Bách khoa, Tạ Quang "
                                       "Bửu, Trần Đại Nghĩa, Lê Thanh Nghị)."}


@pytest.mark.parametrize("text", PLACES)
def test_same_result_as_the_old_code(text) -> None:
    assert handler.run({"text": text}, CONTEXT) == old({"text": text})


@pytest.mark.parametrize("arguments", [{}, {"text": ""}, {"text": "x" * 121}, {"text": 9}, {"text": None},
                                       {"text": "D9", "other": 1}])
def test_bad_input_refused_like_the_old_code(arguments) -> None:
    with pytest.raises(ValidationError):
        api_tools.Place(**arguments)
    tool = load(Config()).get("find_place")
    assert list(tool.inside.input_validator.iter_errors(arguments))


def test_the_longest_text_is_accepted_by_both() -> None:
    arguments = {"text": "x" * 120}
    api_tools.Place(**arguments)
    assert not list(load(Config()).get("find_place").inside.input_validator.iter_errors(arguments))
