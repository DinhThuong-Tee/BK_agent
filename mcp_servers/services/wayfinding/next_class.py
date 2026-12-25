"""«Chỉ đường đến lớp tiếp theo» (bước W5 của docs/wayfinding_plan.md): phòng của buổi học sắp tới trong lịch đã lưu.

Chỉ đọc lịch trên máy: TKB đã nhập và lịch cá nhân (study-profile, personal-calendar); không gọi cổng QLĐT hay
Google. Buổi học là sự kiện có ghi phòng mà skill nhận ra (D9-105, TC-208…), ưu tiên sự kiện là lớp học; sự kiện
không ghi phòng thì bỏ qua.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.clock import now_local
from mcp_servers.services.personal_calendar.models import is_class_event
from mcp_servers.services.wayfinding import places

PHRASE = re.compile(r"(?i)(?<![\w])(?:lớp học|lop hoc|lớp|lop|buổi học|buoi hoc|tiết học|tiet hoc|tiết|tiet|giờ học|gio hoc)"
                    r"\s+(?:tiếp theo|tiep theo|kế tiếp|ke tiep|sắp tới|sap toi|tiếp|tiep|sau)(?![\w])"
                    r"(?:\s+(?:của|cua)\s+(?:tôi|toi|mình|minh|em))?")
LOOK_AHEAD = timedelta(days=7)
STARTED_GRACE = timedelta(minutes=10)  # vừa vào lớp vài phút vẫn tính là lớp này
WEEKDAYS = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ nhật")


@dataclass(frozen=True, slots=True)
class NextClass:
    title: str
    start: datetime
    room: str
    known: bool   # skill nhận ra phòng/tòa này

    @property
    def when(self) -> str:
        return f"{WEEKDAYS[self.start.weekday()]} {self.start:%d/%m} lúc {self.start:%H:%M}"


def _events() -> list[dict]:
    """Sự kiện đã lưu trên máy (TKB và lịch cá nhân), bỏ bản trùng; điểm vá cho test."""
    from app.skill_runtime.personal_calendar import calendar_store
    from mcp_servers.services.study_profile import private_graph
    return list({event["id"]: event for event in [*private_graph.schedule(), *calendar_store.all_events()]}.values())


def _occurrences(event: dict, begin: datetime, end: datetime):
    from mcp_servers.services.study_profile import schedule_times
    return schedule_times.readable_occurrences(event, begin, end)


def find(now: datetime | None = None) -> NextClass | None:
    """``pick`` trên lịch đã lưu trên máy."""
    return pick(_events(), now)


def pick(events: list[dict], now: datetime | None = None) -> NextClass | None:
    """Buổi sắp tới sớm nhất có ghi phòng trong ``events`` (bắt đầu từ 10 phút trước trở đi, trong 7 ngày).

    Ưu tiên buổi học có phòng skill nhận ra, rồi sự kiện bất kỳ có phòng nhận ra, cuối cùng mới là sự kiện có phòng
    lạ (để nói rõ «chưa nhận ra phòng»): trước đây một lịch cá nhân ghi chỗ lạ («Online», «Sân Mỹ Đình») sớm hơn
    che mất lớp thật ngay sau nó (review skill 2026-12-08)."""
    now = now or now_local()
    begin, end = now - STARTED_GRACE, now + LOOK_AHEAD
    best: dict[int, NextClass] = {}  # hạng 0: buổi học, phòng nhận ra · 1: phòng nhận ra · 2: phòng lạ
    for event in events:
        room = str(event.get("room") or "").strip()
        if not room:
            continue
        found = places.find(room)
        known = found is not None and (found.place.campus or found.place.kind == "gate")
        ranks = ([0] if known and is_class_event(event) else []) + ([1] if known else []) + [2]
        for start, _ in _occurrences(event, begin, end):
            if start < begin:
                continue
            for rank in ranks:
                if rank not in best or start < best[rank].start:
                    best[rank] = NextClass(str(event.get("title") or "Buổi học"), start, room, known)
    return next((best[rank] for rank in (0, 1, 2) if rank in best), None)
