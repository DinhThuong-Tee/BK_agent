"""Tải tệp lịch học (.ics): ``GET /v1/calendar/classes.ics``. Tệp dựng ở mcp_servers/services/personal_calendar/ics.py.

Tải về chỉ ghi một tệp trên máy của sinh viên (trang hỏi nơi lưu); không gửi đi đâu, không ghi lên Google. Chỉ trang
của app trên máy này được tải (``require_loopback_origin``).
"""
from __future__ import annotations

from fastapi import APIRouter, Request, Response

from app.core.http_guard import require_loopback_origin
from mcp_servers.services.personal_calendar import ics

router = APIRouter(prefix="/v1/calendar", tags=["calendar"])


@router.get("/classes.ics")
def classes_ics(request: Request) -> Response:
    require_loopback_origin(request)
    return Response(ics.calendar_text(ics.class_events()), media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{ics.FILENAME}"', "Cache-Control": "no-store"})
