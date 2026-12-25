"""Tool get_directions: pinned results of the old code (characterization), and the new handler equal to it on every
input and saved calendar («lớp tiếp theo» reads it), accepted or refused the same way."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.tests.wayfinding_cases import CALENDARS, ROUTES, use_saved
from mcp_servers.tools.campus.get_directions import handler
from app.skill_runtime.wayfinding import api_tools

CONTEXT = SimpleNamespace(config=Config())


def old(arguments: dict) -> dict:
    return api_tools.get_directions(api_tools.Route(**arguments))


def arguments_of(destination: str, origin: str) -> dict:
    return {"destination": destination, **({"origin": origin} if origin else {})}


def test_characterization_of_the_old_code(monkeypatch) -> None:
    use_saved(monkeypatch, "class")
    asks = old({"destination": "D9"})
    assert asks["found"] is False and asks["images"] == [] and "Bạn đang đứng ở đâu?" in asks["text"]
    route = old({"destination": "D9", "origin": "cổng Parabol"})
    assert route["found"] is True and route["text"].startswith("**Từ Cổng Parabol đến tòa D9**\nKhoảng 370 m")
    assert "google.com/maps" in route["text"]
    assert len(route["images"]) == 1 and route["images"][0].startswith("http://127.0.0.1:8000/v1/wayfinding/image/")
    to_class = old({"destination": "lớp tiếp theo", "origin": "thư viện"})
    assert to_class["found"] is True and to_class["text"].startswith("Lớp tiếp theo: **Vật lý 1**, Thứ Năm 03/12 lúc 09:15")


@pytest.mark.parametrize("calendar", sorted(CALENDARS))
@pytest.mark.parametrize("destination, origin", ROUTES)
def test_same_result_as_the_old_code(monkeypatch, calendar, destination, origin) -> None:
    use_saved(monkeypatch, calendar)
    arguments = arguments_of(destination, origin)
    assert handler.run(arguments, CONTEXT) == old(arguments)


def test_the_image_is_served_by_the_app(monkeypatch) -> None:
    """The image address points at the app on 8000, which serves data/wayfinding/out (not at this server)."""
    use_saved(monkeypatch, "empty")
    images = handler.run({"destination": "D9", "origin": "cổng Parabol"}, CONTEXT)["images"]
    assert images and all(image.startswith(Config().app_url + "/v1/wayfinding/image/") for image in images)


@pytest.mark.parametrize("arguments", [{}, {"destination": ""}, {"destination": "x" * 121},
                                       {"destination": "D9", "origin": "x" * 121}, {"destination": "D9", "origin": None},
                                       {"destination": 9}, {"destination": "D9", "from": "C1"}])
def test_bad_input_refused_like_the_old_code(arguments) -> None:
    with pytest.raises(ValidationError):
        api_tools.Route(**arguments)
    assert list(load(Config()).get("get_directions").inside.input_validator.iter_errors(arguments))
