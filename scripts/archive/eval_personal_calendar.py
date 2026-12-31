# Lưu trữ 2026-12-25 (goal 4, docs/lich_su/legacy_chain_removal_plan.md R8): đo bộ đọc yêu cầu lịch trong intents.extract, đã gỡ. Không còn chạy được.
"""Offline evaluation of the deterministic calendar-intent fallback.

No AI provider is contacted. This does not measure the quality of
the configured language model; safe deferrals are reported separately from
correctly understood requests. Run with ``python scripts/eval_personal_calendar.py``.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.tasks import intents as task_intents


NOW = datetime(2026, 11, 3, 10, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))


@dataclass(frozen=True)
class Case:
    text: str
    # Expected event data, or None when the request must be clarified/rejected.
    expected: dict | None
    reason: str = ""


def event(title, day, start, *, weekdays=(), reminder=15, end=None):
    return {"title": title, "day": day, "start": start, "end": end,
            "weekdays": list(weekdays), "reminder_minutes": reminder}


# "mỗi ngày trong tuần" is treated as Monday–Friday in this evaluation;
# without an explicit choice, "cuối tuần" must be clarified.
CASES = [
    Case("Tạo lịch cá nhân họp ngày mai lúc 14h", event("họp", "2026-11-04", "14:00")),
    Case("Thêm lịch làm báo cáo hôm nay lúc 18h30", event("làm báo cáo", "2026-11-03", "18:30")),
    Case("Tạo lịch cá nhân học nhóm ngày mai lúc 09:15", event("học nhóm", "2026-11-04", "09:15")),
    Case("Tạo lịch cá nhân nộp bài ngày 2026-11-06 lúc 14h", event("nộp bài", "2026-11-06", "14:00")),
    Case("Thêm lịch đi khám ngày 06/11/2026 lúc 15h", event("đi khám", "2026-11-06", "15:00")),
    Case("Tạo lịch cá nhân họp sáng mai lúc 8h", event("họp", "2026-11-04", "08:00")),
    Case("Tạo lịch cá nhân học nhóm chiều mai lúc 2h", event("học nhóm", "2026-11-04", "14:00")),
    Case("Tạo lịch cá nhân chạy bộ tối mai lúc 7h", event("chạy bộ", "2026-11-04", "19:00")),
    Case("Tạo lịch cá nhân họp thứ 6 tuần sau lúc 14h", event("họp", "2026-11-13", "14:00")),
    Case("Tạo lịch cá nhân nộp bài thứ 2 tuần sau lúc 9h sáng", event("nộp bài", "2026-11-09", "09:00")),
    Case("Tạo lịch cá nhân họp ngày mai lúc 10h kém 15 sáng", event("họp", "2026-11-04", "09:45")),
    Case("Tạo lịch cá nhân gặp thầy ngày mai lúc 8h kém 5 sáng", event("gặp thầy", "2026-11-04", "07:55")),
    Case("Tạo lịch cá nhân làm bài ngày mai lúc 14h, nhắc trước 15 phút", event("làm bài", "2026-11-04", "14:00")),
    Case("Thêm lịch làm bài ngày mai lúc 14h, nhắc trước 5 phút", event("làm bài", "2026-11-04", "14:00", reminder=5)),
    Case("Tạo lịch cá nhân làm bài ngày mai lúc 14h, nhắc đúng giờ", event("làm bài", "2026-11-04", "14:00", reminder=0)),
    Case("Tạo lịch cá nhân tập thể dục mỗi thứ 2 và thứ 4 lúc 8h sáng", event("tập thể dục", "2026-11-04", "08:00", weekdays=(0, 2))),
    Case("Thêm lịch học tiếng Anh mỗi thứ 6 lúc 19h", event("học tiếng Anh", "2026-11-06", "19:00", weekdays=(4,))),
    Case("Tạo lịch cá nhân đi làm mỗi ngày trong tuần lúc 8h sáng", event("đi làm", "2026-11-04", "08:00", weekdays=(0, 1, 2, 3, 4))),
    Case("Tạo lịch cá nhân uống thuốc ngày nào cũng nhắc lúc 20h", event("uống thuốc", "2026-11-03", "20:00", weekdays=(0, 1, 2, 3, 4, 5, 6))),
    Case("Tạo lịch cá nhân tưới cây hằng ngày lúc 18h", event("tưới cây", "2026-11-03", "18:00", weekdays=(0, 1, 2, 3, 4, 5, 6))),
    Case("Tạo lịch đi chơi cuối tuần lúc 14h", None, "Cuối tuần chưa rõ thứ bảy hay chủ nhật"),
    Case("Tạo lịch cá nhân gặp thầy ngày mai", event("gặp thầy", "2026-11-04", None), "Thiếu giờ"),
    Case("Tạo lịch cá nhân gặp thầy lúc 14h", event("gặp thầy", None, "14:00"), "Thiếu ngày"),
    Case("Tạo lịch cá nhân ngày mai lúc 14h", event(None, "2026-11-04", "14:00"), "Thiếu nội dung"),
    Case("Tạo lịch cá nhân họp ngày mai lúc 8h", None, "Chưa rõ 8 giờ sáng hay tối"),
    Case("Tạo lịch cá nhân gặp thầy ngày mai lúc 7h30", None, "Chưa rõ 7 giờ sáng hay tối"),
    Case("Tạo lịch cá nhân họp ngày mai lúc 25h", None, "Giờ không hợp lệ"),
    Case("Tạo lịch cá nhân họp ngày 31/11/2026 lúc 14h", None, "Ngày không hợp lệ"),
    Case("Tạo lịch cá nhân họp ngày mai lúc 15h90", None, "Phút không hợp lệ"),
    Case("Tạo lịch cá nhân họp ngày mai lúc 23h45", event("họp", "2026-11-04", "23:45")),
    Case("Tạo lịch cá nhân họp ngày mai từ 14h đến 15h", event("họp", "2026-11-04", "14:00", end="15:00")),
    Case("Thêm lịch đọc sách ngày mai lúc 20h, nhắc trước 30 phút", event("đọc sách", "2026-11-04", "20:00", reminder=30)),
    Case("Tạo lịch cá nhân ôn thi thứ 2 hằng tuần lúc 9h sáng", event("ôn thi", "2026-11-09", "09:00", weekdays=(0,))),
    Case("Tạo lịch cá nhân họp ngày mai lúc 14h, nhắc trước 1500 phút", None, "Nhắc trước vượt giới hạn"),
    Case("Đọc lịch cá nhân của tôi tuần này", {"action": "calendar_list", "from_day": "2026-11-02", "to_day": "2026-11-08", "query": ""}),
    Case("Tạo lịch cá nhân học bài ngày mai lúc 21h, không nhắc trước", event("học bài", "2026-11-04", "21:00", reminder=0)),
    Case("Tạo lịch cá nhân gọi mẹ ngày mai lúc 20h", event("gọi mẹ", "2026-11-04", "20:00")),
    Case("Thêm lịch đi siêu thị hôm nay lúc 17h45", event("đi siêu thị", "2026-11-03", "17:45")),
    Case("Đặt lịch học đàn ngày 07/11/2026 lúc 10:30", event("học đàn", "2026-11-07", "10:30")),
    Case("Lên lịch họp nhóm ngày 2026-11-08 lúc 13h", event("họp nhóm", "2026-11-08", "13:00")),
    Case("Tạo lịch cá nhân đọc sách tối mai lúc 9h", event("đọc sách", "2026-11-04", "21:00")),
    Case("Thêm lịch nấu ăn chiều mai lúc 3h", event("nấu ăn", "2026-11-04", "15:00")),
    Case("Tạo lịch cá nhân thi thử ngày mai từ 13h30 đến 15h", event("thi thử", "2026-11-04", "13:30", end="15:00")),
    Case("Thêm lịch uống nước hôm nay lúc 16h, nhắc trước 1 phút", event("uống nước", "2026-11-03", "16:00", reminder=1)),
    Case("Tạo lịch cá nhân gọi điện hôm nay lúc 11h, nhắc trước 60 phút", event("gọi điện", "2026-11-03", "11:00", reminder=60)),
    Case("Thêm lịch nghỉ ngơi ngày mai lúc 12h, nhắc đúng giờ", event("nghỉ ngơi", "2026-11-04", "12:00", reminder=0)),
    Case("Tạo lịch cá nhân gặp bạn sáng mai lúc 10h", event("gặp bạn", "2026-11-04", "10:00")),
    Case("Thêm lịch xem phim ngày 2026-11-05 lúc 23h30", event("xem phim", "2026-11-05", "23:30")),
    Case("Tạo lịch cá nhân học bài ngày mai lúc 6h", None, "Sáu giờ sáng hay tối chưa rõ"),
    Case("Tạo lịch cá nhân họp ngày mai lúc 7:15", None, "Bảy giờ sáng hay tối chưa rõ"),
    Case("Tạo lịch cá nhân họp ngày 29/02/2025 lúc 14h", None, "Ngày nhuận không hợp lệ"),
    Case("Tạo lịch cá nhân họp ngày mai lúc 24h", None, "Giờ 24 không hợp lệ"),
    Case("Tạo lịch cá nhân họp ngày mai lúc 14h60", None, "Phút 60 không hợp lệ"),
    Case("Tạo lịch cá nhân họp ngày mai từ 15h đến 14h", None, "Giờ kết thúc trước giờ bắt đầu"),
    Case("Tạo lịch cá nhân họp ngày mai lúc 14h, nhắc trước 1441 phút", None, "Nhắc quá 24 giờ"),
    Case("Tạo lịch cá nhân họp ngày mai lúc 14h, nhắc trước 5 phút, nhắc đúng giờ", None, "Hai quy tắc nhắc mâu thuẫn"),
    Case("Tạo lịch cá nhân họp ngày mai lúc 14h; gửi thêm email", None, "Nhiều thao tác chưa rõ"),
    Case("Tạo lịch cá nhân họp cuối tuần lúc 14h", None, "Chưa rõ thứ Bảy hay Chủ nhật"),
    Case("Tạo lịch cá nhân đi học mỗi thứ 3 lúc 8h sáng", event("đi học", "2026-11-10", "08:00", weekdays=(1,))),
    Case("Tạo lịch cá nhân họp ngày kia lúc 14h", event("họp", "2026-11-05", "14:00")),
    Case("Tạo lịch họp không phải mỗi thứ 2 lúc 14h", None, "Phủ định quy tắc lặp; không tạo lịch"),
    Case("Tạo lịch họp không phải thứ 6 tuần sau lúc 14h", None, "Phủ định ngày; không tự chọn ngày"),
]


def as_text(value):
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        value = value.isoformat()
        if len(value) == 8 and value.endswith(":00"):
            value = value[:5]
    return value


def inspect(case):
    try:
        result = task_intents.extract(case.text, {}, NOW)
    except task_intents.IntentUnderstandingUnavailable:
        return "safe_deferral", {"action": "unavailable"}
    if result.action == "clarify":
        return ("correct" if case.expected is None else "safe_deferral"), {"action": result.action, "clarification": result.clarification}
    if case.expected is None:
        return "incorrect", {"action": result.action, "events": [e.model_dump(mode="json") for e in result.events]}
    if "action" in case.expected:
        actual = {key: as_text(getattr(result, key)) for key in case.expected}
    elif result.action == "calendar_add" and len(result.events) == 1:
        draft = result.events[0]
        actual = {key: as_text(getattr(draft, key)) for key in case.expected}
    else:
        return "incorrect", {"action": result.action, "events": [e.model_dump(mode="json") for e in result.events]}
    return ("correct" if actual == case.expected else "incorrect"), actual


def main():
    print(f"Offline fallback evaluation; now={NOW.isoformat()} ({NOW.tzinfo})")
    print("Categories: correct / safe_deferral / incorrect. No AI or network calls.")
    totals = {"correct": 0, "safe_deferral": 0, "incorrect": 0}
    config = SimpleNamespace(intent_api_key=None, intent_local_fast_path=True)
    with patch.object(task_intents, "settings", config), patch.object(task_intents, "semantic_extract", side_effect=AssertionError("network forbidden")):
        for index, case in enumerate(CASES, 1):
            status, actual = inspect(case)
            totals[status] += 1
            print(f"{index:02d} [{status}] {case.text}")
            if status != "correct":
                print("    expected:", json.dumps(case.expected, ensure_ascii=False), case.reason)
                print("    actual:  ", json.dumps(actual, ensure_ascii=False))
    print("TOTAL", json.dumps(totals, ensure_ascii=False), "cases=", len(CASES))
    return 1 if totals["incorrect"] else 0


if __name__ == "__main__":
    sys.exit(main())
