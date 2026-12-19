"""«Mở trong app» from a browser tab (owner, 2026-12-18; web/src/layout/SurfaceSwitch.tsx).

GET /v1/desktop/status says whether this server runs inside the desktop app, so the browser shows the button only
then. POST /v1/desktop/show asks the desktop window to load the same page (app/core/desktop_events.py show_page): a
path of this app only, and only from the app's own page clicked by the student (require_page_click), so another site
open in the browser cannot drive the window. The other way, «Mở trên web», needs no route: the window opens the
address in the system browser through its bridge (desktop/bridge.py open_external).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core import desktop_events
from app.core.http_guard import require_page_click

router = APIRouter()
NO_APP = "BK-Agent không chạy dưới dạng app trên máy này, nên không có cửa sổ để mở."
BAD_PATH = "Chỉ mở được các trang của BK-Agent."


class ShowRequest(BaseModel):
    path: str = Field(max_length=desktop_events.MAX_PATH)


@router.get("/v1/desktop/status")
def desktop_status() -> dict[str, bool]:
    return {"in_app": desktop_events.in_app()}


@router.post("/v1/desktop/show", dependencies=[Depends(require_page_click)])
def desktop_show(request: ShowRequest) -> dict[str, bool]:
    if desktop_events.safe_page_path(request.path) is None:
        raise HTTPException(422, BAD_PATH)
    if not desktop_events.in_app():
        raise HTTPException(409, NO_APP)
    if not desktop_events.show_page(request.path):
        raise HTTPException(503, "Chưa mở được cửa sổ BK-Agent. Hãy mở app từ biểu tượng ở khay.")
    return {"shown": True}
