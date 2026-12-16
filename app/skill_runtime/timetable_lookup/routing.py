"""Route từ khóa của skill Tra cứu thời khóa biểu: câu hỏi lịch học đã lưu theo ngày hay tuần («hôm nay học gì», «tuần 12
học những môn gì», «lịch học tuần này») chạy ``saved_days`` như /homnay, và «xuất / tải lịch học (ra file ics)» chạy
như /tkb xuất; «đối chiếu / so sánh lịch học với file TKB», «lịch học có bị đổi phòng không» chạy như /tkb đối chiếu.
Không qua mô hình hiểu ý định (skill vẫn ngoài prompt ý định).

Chỉ nhận khi câu có cả mốc ngày/tuần mà ``saved_days.parse`` đọc được và ý hỏi lịch học; câu có động từ thao tác lịch
(tạo, thêm, xóa, sửa, nhắc, đưa vào…) và câu hỏi «trong lịch (của mình)» để lại cho tác vụ lịch, «lịch thi», «học kỳ» và câu tư vấn môn học để lại cho
Hỏi đáp. Đo bằng evals/routing/*.jsonl (nhãn ``timetable``); ``timetable_holdout.jsonl`` do agent không thấy luật viết.
"""
from __future__ import annotations

import re

from app.core.routing_text import command_text
from app.core.skills.api import Match, Turn
from app.core.tasks.helpers import reply

WHEN = re.compile(r"\b(?:hom nay|hnay|ngay mai|mai|tuan (?:nay|sau|toi|thu \d{1,2}|\d{1,2})|\d{1,2}/\d{1,2}(?:/\d{2,4})?)\b")
ASKS = re.compile(r"\b(?:hoc (?:gi|mon gi|nhung mon gi|mon nao|lop nao|o dau|o phong nao|phong nao|may tiet|tiet may)"
                  r"|co (?:tiet|lop|buoi hoc|may tiet|mon nao|mon gi)\b|may gio (?:\w+ )?(?:vao |di )?hoc\b"
                  r"|vao hoc (?:luc )?may gio|lich hoc|tkb|thoi khoa bieu)\b")
EXPORT = re.compile(r"\b(?:xuat|tai|export)\b.*\b(?:lich hoc|tkb|thoi khoa bieu)\b")
# Thao tác trên lịch (tác vụ lịch cá nhân), mốc chung của Trường, tư vấn chọn môn.
NOT_OURS = re.compile(r"\b(?:tao|them|xoa|huy|sua|doi|doi lich|nhac|dat lich|dua|chuyen|ghi|luu|dong bo|google|outlook"
                      r"|trong lich|lich cua|lich thi|thi cuoi ky|thi giua ky|hoc ky|ky nay|nen hoc|dang ky)\b")


TIMETABLE = re.compile(r"\b(?:lich hoc|tkb|thoi khoa bieu)\b")
# «đối chiếu / so sánh / kiểm tra … TKB», hoặc hỏi lớp đã lưu «bị đổi / bị hủy / có thay đổi» trong TKB: /tkb đối chiếu.
# Một lệnh sửa («đổi phòng lịch học … thành …») không có «bị / có … đổi» nên vẫn là tác vụ lịch.
COMPARE = re.compile(r"\b(?:doi chieu|so sanh|kiem tra|bi doi|bi huy|co doi|co thay doi|thay doi gi)\b")


def match(turn: Turn) -> Match | None:
    if turn.has_attachment:
        return None
    value = command_text(turn.question)
    if COMPARE.search(value) and TIMETABLE.search(value) and not re.search(r"\b(?:tao|them|xoa|nhac|google|outlook)\b", value):
        return Match("timetable-lookup", "timetable", {"compare": True})
    if EXPORT.search(value) and not re.search(r"\b(?:google|outlook|dong bo|xoa|huy|tao)\b", value):
        return Match("timetable-lookup", "timetable", {"export": True})
    if NOT_OURS.search(value) or not WHEN.search(value) or not ASKS.search(value):
        return None
    return Match("timetable-lookup", "timetable")


def respond(turn: Turn, found: Match):
    from mcp_servers.services.timetable_lookup import compare, lookup, saved_days
    if found.data.get("compare"):
        return reply(*compare.answer(turn.question, lookup.parse(turn.question)["semester"]))
    if found.data.get("export"):
        return reply(*saved_days.export_answer())
    return reply(*(saved_days.answer(turn.question) or saved_days.answer("hôm nay")))
