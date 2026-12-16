"""Tool ``find_place`` (skill wayfinding). Same result as the app's ``find_place``
(app/skill_runtime/wayfinding/api_tools.py, deprecated); the places and their wording are mcp_servers/services/wayfinding/.
"""
from __future__ import annotations

from mcp_servers.services.wayfinding import directions, places


def run(arguments: dict, context) -> dict:
    text = arguments["text"]
    found = places.find(text)
    if found is None:
        return {"found": False, "text": f"Chưa nhận ra «{text}» trong khu Bách khoa. {directions.SCOPE}"}
    latitude, longitude = found.place.point
    return {"found": True, "text": directions.where(found), "lat": latitude, "lon": longitude}
