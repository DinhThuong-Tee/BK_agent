"""Tool ``find_place`` (skill wayfinding). Same result as the app's ``find_place``
(skills/wayfinding/scripts/api_tools.py, deprecated); the place data and its wording stay in
skills/wayfinding/scripts/ until they move to mcp_servers/services/ (docs/mcp_server_plan.md, bước 4a).
"""
from __future__ import annotations

from skills.wayfinding.scripts import directions, places


def run(arguments: dict, context) -> dict:
    text = arguments["text"]
    found = places.find(text)
    if found is None:
        return {"found": False, "text": f"Chưa nhận ra «{text}» trong khu Bách khoa. {directions.SCOPE}"}
    latitude, longitude = found.place.point
    return {"found": True, "text": directions.where(found), "lat": latitude, "lon": longitude}
