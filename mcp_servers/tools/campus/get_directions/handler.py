"""Tool ``get_directions`` (skill wayfinding). Same result as the app's ``get_directions``
(app/skill_runtime/wayfinding/api_tools.py, deprecated). The route image is drawn into data/wayfinding/out, which the
app serves at /v1/wayfinding/image/<id>; its address uses the app's fixed URL (``Config.app_url``). The routing code is
mcp_servers/services/wayfinding/directions.py.
"""
from __future__ import annotations

from mcp_servers.services.wayfinding import directions


ASK_NEXT_CLASS = ("BK-Agent không biết lịch học của người dùng của bạn. Gọi next_class với events (lịch của họ), rồi gọi lại "
                  "get_directions với phòng nhận được.")


def run(arguments: dict, context) -> dict:
    return _result(directions.answer(_words(arguments)), context)


def run_outside(arguments: dict, context) -> dict:
    """For an agent outside the app: from the map only; «lớp tiếp theo» would be the student's saved class
    (DECISIONS.md D32)."""
    words = _words(arguments)
    if directions.names_the_timetable(words):
        return {"found": False, "text": ASK_NEXT_CLASS, "images": []}
    return _result(directions.to_place(words), context)


def _words(arguments: dict) -> str:
    origin = arguments.get("origin", "")
    return arguments["destination"] + (f" từ {origin}" if origin.strip() else "")


def _result(answer: tuple, context) -> dict:
    text, status, *rest = answer
    images = [context.config.app_url + action["image_url"] for action in (rest[0] if rest else ())
              if action.get("type") == "route_map" and action.get("image_url")]
    return {"found": status == "done", "text": text, "images": images}
