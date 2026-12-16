"""Hai buổi học liền nhau ở hai tòa xa nhau: đi bộ (theo đồ thị chỉ đường) lâu hơn giờ nghỉ giữa hai buổi.

Chỉ đọc lịch đã lưu trên máy (TKB đã nhập và lịch cá nhân, như ``next_class``) và dữ liệu bản đồ
config/wayfinding/; không gọi cổng QLĐT, Google hay dịch vụ bản đồ. Chỉ xét buổi học (``models.is_class_event``) có
phòng ở một tòa của trường; hai buổi cùng tòa, chồng giờ (việc của kiểm tra trùng lịch) hoặc nghỉ hơn
``MAX_GAP`` thì bỏ qua. Chạy từ «chỉ đường giữa các lớp» và từ ``task_transfers`` (báo một lần khi lịch học đã
lưu đổi trong cuộc trò chuyện).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import lru_cache

from app.core.clock import now_local
from mcp_servers.services.personal_calendar.models import is_class_event
from mcp_servers.services.wayfinding import directions, graph as graph_mod, next_class, places

PHRASE = re.compile(r"(?i)(?<![\w])(?:giữa|giua)\s+(?:các\s+|cac\s+|hai\s+|2\s+)?(?:lớp|lop|buổi học|buoi hoc|tiết|tiet)(?![\w])"
                    r"|(?<![\w])(?:kịp|kip)\s+(?:giờ|gio|sang|chuyển|chuyen)\s*(?:lớp|lop|tòa|toa)?(?![\w])")
MAX_GAP = timedelta(minutes=60)    # nghỉ lâu hơn thì luôn kịp
HORIZON = timedelta(days=182)      # một học kỳ tính từ hôm nay
LIMIT = 10
# Lên hay xuống một tầng bằng cầu thang: ước tính của app (không phải số liệu của Trường), như tốc độ đi bộ.
STAIRS_MIN_PER_FLOOR = 0.5
NOTE = ("Giờ đi bộ ước theo bản đồ OpenStreetMap với 4,5 km/h, cộng khoảng 30 giây mỗi tầng cầu thang (tầng theo số "
        "phòng: 301 là tầng 3; chưa tính chờ thang máy). Xem đường: nhắn «chỉ đường đến <phòng sau> từ <tòa trước>».")


@dataclass(frozen=True, slots=True)
class Transfer:
    """Một cặp buổi liền nhau lặp lại cùng thứ, cùng giờ: báo một dòng cho cả chuỗi."""
    before_title: str
    before_room: str
    before_end: time
    after_title: str
    after_room: str
    after_start: time
    first: date
    count: int
    gap: int        # phút nghỉ
    walk: int       # phút đi bộ, kể cả cầu thang
    metres: float
    floors: int = 0  # số tầng cầu thang: xuống từ phòng trước, lên tới phòng sau

    @property
    def key(self) -> str:
        """Định danh để không báo lại cùng một cặp (giữ trong trạng thái phiên)."""
        return "|".join([self.before_title, self.before_room, f"{self.before_end:%H:%M}", self.after_title,
                         self.after_room, f"{self.after_start:%H:%M}", str(self.first.weekday())])

    def line(self) -> str:
        when = f"{next_class.WEEKDAYS[self.first.weekday()]}, từ {self.first:%d/%m}" + (
            f" ({self.count} buổi)" if self.count > 1 else "")
        return (f"• {when}: «{self.before_title}» ở {self.before_room} hết {self.before_end:%H:%M}, «{self.after_title}» "
                f"ở {self.after_room} bắt đầu {self.after_start:%H:%M}: nghỉ {self.gap} phút, đi bộ khoảng "
                f"{directions._metres(self.metres)}" + (f" và {self.floors} tầng cầu thang" if self.floors else "")
                + f" (khoảng {self.walk} phút).")


@lru_cache(maxsize=512)
def walk(a: places.Place, b: places.Place) -> tuple[float, int] | None:
    """(mét, phút) đi bộ giữa hai tòa theo đồ thị chỉ đường; None khi không tìm được đường."""
    world = graph_mod.load()
    route = world.route(world.snaps_for(a), world.snaps_for(b))
    if route is None:
        return None
    return route.length, max(1, math.ceil(route.length / directions.WALK_M_PER_MIN))


def _campus_room(room: str) -> places.Destination | None:
    found = places.find(room) if room else None
    return found if found is not None and found.place.campus else None


def _classes(events: list[dict]):
    for event in events:
        room = str(event.get("room") or "").strip()
        if room and is_class_event(event):
            found = _campus_room(room)
            if found is not None:
                yield event, room, found


def minutes_between(a: places.Destination, b: places.Destination) -> tuple[float, int, int] | None:
    """(mét, phút, số tầng cầu thang) từ phòng ``a`` sang phòng ``b`` ở tòa khác: đường đi bộ cộng xuống từ tầng
    của ``a`` và lên tới tầng của ``b`` (tầng 1 là tầng trệt; phòng không rõ tầng tính như tầng trệt)."""
    measured = walk(a.place, b.place)
    if measured is None:
        return None
    floors = max(0, (a.floor or 1) - 1) + max(0, (b.floor or 1) - 1)
    metres = measured[0]
    return metres, max(1, math.ceil(metres / directions.WALK_M_PER_MIN + STAIRS_MIN_PER_FLOOR * floors)), floors


def signature(events: list[dict]) -> str:
    """Dấu của các buổi học có phòng: đổi khi một lớp được thêm, bớt, đổi giờ, đổi phòng hay đổi tuần."""
    fields = ("id", "title", "room", "day", "start", "end", "recurrence", "excluded_starts", "week_start", "week_end")
    rows = sorted(json.dumps([event.get(name) for name in fields], ensure_ascii=False, default=str)
                  for event, _, _ in _classes(events))
    return hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()[:20]


def find(events: list[dict] | None = None, begin: datetime | None = None,
         end: datetime | None = None) -> tuple[list[Transfer], int]:
    """(các cặp không kịp đi bộ, số cặp buổi liền nhau khác tòa đã xét) từ ``begin`` (mặc định bây giờ) trong
    ``HORIZON``; mỗi chuỗi lặp lại cùng thứ và cùng giờ gộp thành một ``Transfer``."""
    events = next_class._events() if events is None else events
    begin = begin or now_local()
    end = end or begin + HORIZON
    by_day: dict[date, list] = defaultdict(list)
    for event, room, found_room in _classes(events):
        for start, finish in next_class._occurrences(event, begin, end):
            by_day[start.date()].append((start, finish, event, room, found_room))
    found: dict[tuple, dict] = {}
    checked = set()
    for day in sorted(by_day):
        items = sorted(by_day[day], key=lambda item: (item[0], item[1]))
        for (_, end_a, event_a, room_a, dest_a), (start_b, _, event_b, room_b, dest_b) in zip(items, items[1:]):
            gap = start_b - end_a
            if dest_a.place == dest_b.place or gap < timedelta(0) or gap > MAX_GAP:
                continue
            key = (event_a.get("id"), event_b.get("id"), end_a.time(), start_b.time(), day.weekday())
            checked.add(key)
            measured = minutes_between(dest_a, dest_b)
            gap_min = int(gap.total_seconds() // 60)
            if measured is None or measured[1] <= gap_min:
                continue
            if key in found:
                found[key]["count"] += 1
                continue
            found[key] = {"before_title": str(event_a.get("title") or "Buổi học"), "before_room": room_a,
                          "before_end": end_a.time(), "after_title": str(event_b.get("title") or "Buổi học"),
                          "after_room": room_b, "after_start": start_b.time(), "first": day, "count": 1,
                          "gap": gap_min, "walk": measured[1], "metres": measured[0], "floors": measured[2]}
    transfers = [Transfer(**value) for value in found.values()]
    return sorted(transfers, key=lambda item: (item.first.weekday(), item.before_end)), len(checked)


def notice(transfers: list[Transfer]) -> str:
    lines = [item.line() for item in transfers[:LIMIT]]
    more = [f"… và {len(transfers) - LIMIT} cặp khác («chỉ đường giữa các lớp»)."] if len(transfers) > LIMIT else []
    return "\n".join(["⚠️ Hai lớp liền nhau có thể không kịp đi bộ trong giờ nghỉ:", *lines, *more, NOTE])


def answer() -> tuple[str, str]:
    """«Chỉ đường giữa các lớp»: các cặp buổi liền nhau không kịp đi bộ trong lịch đã lưu trên máy."""
    from app.core import progress
    progress.report("Đọc lịch học đã lưu (trên máy)")
    events = next_class._events()
    if not any(True for _ in _classes(events)):
        return ("Mình chưa thấy buổi học nào có ghi phòng ở một tòa của trường trong lịch đã lưu trên máy. Bạn ghi nhận "
                "TKB (dán bảng lớp hoặc «đưa các lớp vừa đăng ký vào lịch») rồi hỏi lại nhé.", "needs_information")
    progress.report("Tính đường đi bộ giữa các lớp liền nhau")
    transfers, checked = find(events)
    if transfers:
        return notice(transfers), "done"
    if not checked:
        return ("Trong học kỳ tới, lịch đã lưu không có hai buổi học liền nhau (nghỉ dưới 1 giờ) ở hai tòa khác nhau.",
                "done")
    return (f"Các buổi học liền nhau ở hai tòa khác nhau trong lịch đã lưu ({checked} cặp) đều đủ giờ nghỉ để đi bộ. {NOTE}",
            "done")
