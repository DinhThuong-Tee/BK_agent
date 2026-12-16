"""Tool ``get_directions`` (skill wayfinding). Same result as the app's ``get_directions``
(skills/wayfinding/scripts/api_tools.py, deprecated). The route image is drawn into data/wayfinding/out, which the
app serves at /v1/wayfinding/image/<id>; its address uses the app's fixed URL (``Config.app_url``). The routing code
stays in skills/wayfinding/scripts/ until it moves to mcp_servers/services/ (docs/mcp_server_plan.md, bước 4a).
"""
from __future__ import annotations

from skills.wayfinding.scripts import directions


def run(arguments: dict, context) -> dict:
    origin = arguments.get("origin", "")
    text = arguments["destination"] + (f" từ {origin}" if origin.strip() else "")
    text, status, *rest = directions.answer(text)
    images = [context.config.app_url + action["image_url"] for action in (rest[0] if rest else ())
              if action.get("type") == "route_map" and action.get("image_url")]
    return {"found": status == "done", "text": text, "images": images}
