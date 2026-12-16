"""Mixin của TaskAgent (hook ``turn_notices``): khi file TKB mới nhất trong data/tkb đổi (file mới của kỳ, hay Trường
cập nhật rồi sinh viên tải lại), lượt chat kế tiếp chạy ``compare.check`` và báo một lần dưới câu trả lời những lớp đã
lưu lệch với file.

Dấu của file (tên, thời điểm sửa, kích thước) giữ theo máy trong ``SEEN_FILE``, không theo phiên: file đặt vào lúc app
tắt vẫn được báo ở cuộc trò chuyện mới, và mở chat mới không báo lại cùng một file. Lần đầu thấy một file cũng xét
(lịch đã lưu có thể đã lệch sẵn). File khớp, chưa có lớp nào đã lưu hay không đọc được thì im lặng. Chỉ đọc: sửa lịch
vẫn qua bản nháp và «Cho phép một lần»; xem lại lúc nào cũng được bằng câu «đối chiếu lịch học».
"""
from __future__ import annotations

import json

from app.core.settings import ROOT
from mcp_servers.services.academic_registration import timetable
from mcp_servers.services.timetable_lookup import compare

SEEN_FILE = ROOT / "data" / "timetable-compare-seen.json"
SHOWN = 8


def file_mark(folder=None) -> str | None:
    """The newest timetable file as name, modification time and size; None when there is none."""
    files = timetable._files(folder or timetable.FOLDER)
    if not files:
        return None
    stat = files[0].stat()
    return f"{files[0].name}|{stat.st_mtime_ns}|{stat.st_size}"


def _seen() -> str | None:
    try:
        return json.loads(SEEN_FILE.read_text(encoding="utf-8")).get("file")
    except (OSError, ValueError, AttributeError):
        return None


def _remember(mark: str) -> None:
    SEEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    SEEN_FILE.write_text(json.dumps({"file": mark}, ensure_ascii=False), encoding="utf-8")


def notice(report: compare.Report) -> str:
    lines = list(report.changed[:SHOWN])
    if len(report.changed) > SHOWN:
        lines.append(f"- … và {len(report.changed) - SHOWN} lớp khác.")
    return "\n".join([f"📅 File TKB {report.name} vừa đổi: {len(report.changed)} lớp đã lưu lệch với file.", *lines, "",
                      compare.FIX_HINT + " Xem lại đầy đủ: nhắn «đối chiếu lịch học»."])


class TimetableChangeNoticesMixin:
    def turn_notices(self, state):
        mark = file_mark()
        if mark is None or mark == _seen():
            return []
        _remember(mark)  # before the check: a file that cannot be read is not tried again every turn
        report = compare.check(None)
        if isinstance(report, tuple) or not report.changed:
            return []
        return [notice(report)]
