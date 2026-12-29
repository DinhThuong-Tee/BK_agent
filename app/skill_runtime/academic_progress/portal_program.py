"""/tiendo chương trình: the student's training programme read from ctt-sis.hust.edu.vn (``sis_pages._program``, read
only): each course with its group («Loại HP»), recommended term, credits and, once studied, its letter.

A row whose course code is not one this code knows is left out and counted, never guessed. The group rows' own counts
and credits («Count=…, Tổng TC: …, Tổng đạt: …») are the page's figures and are shown as they are; when a group has
fewer course rows than its count (a collapsed group, a paged grid) the answer says so instead of filling in. "Bắt buộc"
is shown only as the page gives it: when the check box cannot be read, no course is called compulsory. Nothing is
saved and nothing is kept between turns.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from app.core import progress as steps
from app.core.routing_text import fold
from app.skill_runtime.academic_progress.portal_marks import GRADES, _cell, _number, _show, sis_run
from app.skill_runtime.academic_registration.qldt_portal import SIGN_IN_WAIT

CODE = re.compile(r"[A-Z]{1,4}\d{3,4}[A-Z]?")
PASSED = tuple(grade for grade in GRADES if grade != "F")
READING = "Đọc chương trình đào tạo trên ctt-sis"
ASKS = re.compile(r"\bchuong trinh\b|\bctdt\b")
COUNT = re.compile(r"Count\s*=\s*(\d+)")
TOTAL = re.compile(r"Tổng TC:\s*([\d.,]*)")
EARNED = re.compile(r"Tổng đạt:\s*([\d.,]*)")


class PortalData(ValueError):
    """The page answered, but with no row this code can read."""


@dataclass(frozen=True)
class Course:
    group_code: str | None
    group: str | None          # «Loại HP», e.g. "Tự chọn GDTC C"
    code: str
    title: str
    term: str | None           # recommended term of the programme ("3"), as the page writes it
    required: bool | None      # None: the page's check box was not readable
    credits: Decimal | None    # «TC ĐT»
    studied_code: str | None   # «Mã HP học»: the course actually studied for it, when there is one
    letter: str | None
    score: Decimal | None      # «Điểm số», 0–4


@dataclass(frozen=True)
class Group:
    code: str | None
    name: str | None
    count: int | None
    credits: Decimal | None    # «Tổng TC» of the page
    earned: Decimal | None     # «Tổng đạt» of the page; None when the page leaves it empty


def asks(args: str) -> bool:
    """«/tiendo chương trình» (or «ctđt»): the training programme, not the per-term summary."""
    return bool(ASKS.search(fold(args or "")))


def passed(course: Course) -> bool:
    return course.letter in PASSED


def _text(raw, limit: int) -> str | None:
    return " ".join(str(raw or "").split())[:limit] or None


def _code(raw) -> str | None:
    value = re.sub(r"\s+", "", str(raw or "")).upper()
    return value if CODE.fullmatch(value) else None


def parse(records) -> tuple[list[Course], int]:
    """(courses in the page's order, rows left out); PortalData when there are rows but none is readable."""
    if not isinstance(records, list):
        raise PortalData("không phải danh sách")
    courses, skipped = [], 0
    for row in records:
        code = _code(row.get("code")) if isinstance(row, dict) else None
        if code is None:
            skipped += 1
            continue
        letter = _text(row.get("letter"), 10)
        required = row.get("required")
        courses.append(Course(
            _text(row.get("group_code"), 20), _text(row.get("group_name"), 120), code,
            _text(row.get("name"), 200) or "", _text(row.get("term"), 10),
            required if isinstance(required, bool) else None,
            _number(row.get("credits_program"), high=Decimal(60)), _code(row.get("replaces_code")),
            letter.upper() if letter and letter.upper() in GRADES else letter,
            _number(row.get("score"), high=Decimal(4))))
    if records and not courses:
        raise PortalData("không có dòng nào đọc được")
    return courses, skipped


def groups(rows) -> list[Group]:
    """The page's groups as they will be shown: each «Loại HP» row, and a «Mã loại HP» row that has none under it."""
    found: list[tuple[str, Group]] = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or row.get("level") not in {"code", "type"}:
            continue
        text = _text(row.get("text"), 300) or ""
        name = re.sub(r"^(?:Mã loại HP|Loại HP):\s*", "", text)
        name = re.sub(r"\s*\(Count=.*$", "", name).strip() or None
        count = COUNT.search(text)
        total, earned = TOTAL.search(text), EARNED.search(text)
        found.append((row["level"], Group(
            _text(row.get("code"), 20), name if row["level"] == "type" else None, int(count.group(1)) if count else None,
            _number(total.group(1), high=Decimal(1000)) if total else None,
            _number(earned.group(1), high=Decimal(1000)) if earned else None)))
    return [group for index, (level, group) in enumerate(found)
            if level == "type" or index + 1 == len(found) or found[index + 1][0] != "type"]


def read(wait: int = SIGN_IN_WAIT) -> tuple[tuple[list[Course], list[Group], int] | None, str]:
    """((courses, groups, rows left out), status) read from ctt-sis now; status as ``portal_marks.read``."""
    result = sis_run("program", READING, wait)
    status = result.get("status") or "unavailable"
    if status != "finished":
        return None, status
    try:
        courses, skipped = parse(result.get("records"))
    except PortalData:
        return None, "data"
    steps.detail(f"{len(courses)} môn")
    return (courses, groups(result.get("groups")), skipped), "finished"


NOTES = {
    "authentication_required": "Mình đã mở trang chương trình đào tạo ctt-sis trong cửa sổ trình duyệt nhưng chưa thấy bạn "
                               "đăng nhập. Bạn đăng nhập trong cửa sổ đó (không gửi mật khẩu vào chat) rồi gõ lại lệnh.",
    "busy": "Cửa sổ trình duyệt của cổng trường đang làm một việc khác. Bạn gõ lại lệnh sau ít phút.",
    "timeout": "Trang chương trình đào tạo ctt-sis không phản hồi, nên mình chưa đọc được.",
    "data": "Trang chương trình đào tạo ctt-sis không có dòng nào có mã học phần đúng dạng, nên mình không dùng.",
    "mismatch": "Không thấy bảng chương trình đào tạo trên trang ctt-sis, nên mình không đọc gì.",
}
UNREADABLE = "Mình chưa đọc được chương trình đào tạo trên ctt-sis lúc này."


def note(status: str) -> str:
    return NOTES.get(status, UNREADABLE)


def _label(group_code: str | None, name: str | None) -> str:
    return name or (f"Mã loại HP {group_code}" if group_code else "—")


def render(courses: list[Course], found: list[Group], skipped: int = 0) -> str:
    lines = ["**Chương trình đào tạo** (ctt-sis)", "",
             "| Mã loại | Loại HP | Số môn | Đã đạt | TC (trang) | TC đạt (trang) |", "|---|---|---|---|---|---|"]
    short = []
    for group in found:
        rows = [course for course in courses if course.group_code == group.code
                and (group.name is None or course.group == group.name)]
        lines.append(f"| {_cell(group.code)} | {_cell(_label(group.code, group.name))} | "
                     f"{group.count if group.count is not None else len(rows)} | {sum(map(passed, rows))} | "
                     f"{_show(group.credits)} | {_show(group.earned)} |")
        if group.count is not None and group.count != len(rows):
            short.append(f"{_label(group.code, group.name)} (trang ghi {group.count}, đọc được {len(rows)})")
    if not found:
        lines = lines[:2]
    done = [course for course in courses if passed(course)]
    lines += ["", f"- {len(courses)} môn trong chương trình, {len(done)} môn đã có điểm đạt (D trở lên)."]
    known = any(course.required is not None for course in courses)
    left = [course for course in courses if not passed(course) and (course.required or not known)]
    lines += ["", f"**{'Môn bắt buộc chưa đạt' if known else 'Môn chưa đạt'}** ({len(left)} môn)"]
    if left:
        lines += ["", "| Mã HP | Tên | Kỳ học | TC | Loại HP | Điểm chữ |", "|---|---|---|---|---|---|"]
        for course in sorted(left, key=lambda item: (int(item.term) if (item.term or "").isdigit() else 99, item.code)):
            lines.append(f"| {course.code} | {_cell(course.title)} | {_cell(course.term)} | {_show(course.credits)} "
                         f"| {_cell(_label(course.group_code, course.group))} | {_cell(course.letter)} |")
    else:
        lines.append("Không còn môn nào.")
    swapped = [course for course in courses if course.studied_code and course.studied_code != course.code]
    if swapped:
        lines += ["", "- Học bằng mã khác: " + "; ".join(f"{course.code} → {course.studied_code}"
                                                      for course in swapped) + "."]
    if not known:
        lines.append("- Mình không đọc được cột «Bắt buộc» trên trang, nên liệt kê mọi môn chưa đạt, kể cả môn tự chọn.")
    if short:
        lines.append("- Nhóm có ít dòng hơn số trang ghi (nhóm đang thu gọn hoặc bảng chia trang): " + "; ".join(short)
                     + ". Số «Đã đạt» của các nhóm đó chưa đủ.")
    if skipped:
        lines.append(f"- {skipped} dòng không có mã học phần đúng dạng nên không hiện.")
    lines += ["", "Trang không ghi tổng số tín chỉ tối thiểu để tốt nghiệp, và các nhóm tự chọn, mô đun chỉ cần học một "
                  "phần nên không cộng dồn được: mình không tính ra số tín chỉ «còn thiếu». Muốn biết chính xác, dùng "
                  "«Kiểm tra điều kiện tốt nghiệp» trên ctt-daotao.hust.edu.vn."]
    lines += ["", "Số liệu đọc trực tiếp từ trang; «TC» và «TC đạt» là con số trang ghi cho từng nhóm. Chỉ đọc, "
                  "mình không lưu gì."]
    return "\n".join(lines)


def command_answer() -> tuple[str, str]:
    """(text, status) of «/tiendo chương trình»."""
    got, status = read()
    if got is None:
        return note(status), "needs_information"
    courses, found, skipped = got
    if not courses:
        return "Trang chương trình đào tạo ctt-sis chưa có môn nào.", "done"
    return render(courses, found, skipped), "done"
