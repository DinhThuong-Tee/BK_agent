"""The timetable on QLĐT for the user of an agent outside the app: ``POST /v1/guest-portal/timetable``, called by the MCP
tool ``read_portal_timetable`` when the caller is not the app's own agent. The window and its sign-in are
``guest_portal``'s; the reading is not kept, so the student's calendar drafts never see it."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.http_guard import require_local_json
from app.skill_runtime.academic_registration import guest_portal
from app.skill_runtime.timetable_lookup import portal_timetable

router = APIRouter(prefix="/v1/guest-portal", tags=["guest portal"], include_in_schema=False,
                   dependencies=[Depends(require_local_json)])


def _timetable(result: dict) -> str:
    classes = portal_timetable.parse(result.get("headers") or [], result.get("rows") or [])
    return portal_timetable.render(classes, paged=bool(result.get("paged")), offer="")


@router.post("/timetable")
def timetable() -> dict:
    return guest_portal.answer("my_timetable", _timetable)
