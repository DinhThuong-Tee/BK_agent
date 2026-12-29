"""/tiendo điểm: the student's marks per course and attempt (retakes included), read from ctt-sis.hust.edu.vn
(``sis_pages._course_marks``, read only); /tiendo lưu điểm: a draft that saves them into the study profile.

Each row of the page is one attempt: term, course code, title, credits, class, process and exam scores, letter. A row
whose cells are not what this code knows is left out and counted, never guessed. Nothing is saved by reading: the
draft goes through the TaskAgent's ``index_document`` (preview → «chốt», or «chốt thay thế» when a saved grade
differs), like any profile write. The graph keeps one grade per course, so a course studied more than once is saved
with its highest letter (the attempt that counts, progress.py), and the draft says so. The latest read is kept in
memory ``FRESH_SECONDS`` so the save does not open the site again; nothing is written to disk.
"""
from __future__ import annotations

import contextvars
import re
import time
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.core import progress as steps
from app.core.routing_text import fold
from app.core.tasks.intent_schema import AcademicFact, Intent
from app.skill_runtime.academic_registration.qldt_portal import SIGN_IN_WAIT, portal as qldt
from app.skill_runtime.study_profile.task_profile import PORTAL_MARKS

FRESH_SECONDS = 30 * 60
SEMESTER = re.compile(r"\d{5}")
CODE = re.compile(r"[A-Z]{2,4}\d{3,4}[A-Z]?")
GRADES = ("A+", "A", "B+", "B", "C+", "C", "D+", "D", "F")  # highest first
MAX_FACTS = 200  # Intent.facts
READING = "Đọc bảng điểm từng môn trên ctt-sis"
ASKS = re.compile(r"\bdiem\b")
_last: dict = {}


class PortalData(ValueError):
    """The page answered, but with no row this code can read."""


@dataclass(frozen=True)
class Attempt:
    semester: str
    code: str
    title: str
    credits: Decimal | None
    class_id: str | None
    process: Decimal | None
    exam: Decimal | None
    letter: str | None      # the page's own text, e.g. "B+", "R"; None while there is no mark yet


def asks(args: str) -> bool:
    """«/tiendo điểm»: the marks per course, not the per-term summary."""
    return bool(ASKS.search(fold(args or "")))


def _number(raw, low=Decimal(0), high=Decimal(10)) -> Decimal | None:
    if raw is None or isinstance(raw, bool):
        return None
    try:
        value = Decimal(str(raw).replace(",", "."))
    except InvalidOperation:
        return None
    return value if value.is_finite() and low <= value <= high else None


def parse(records) -> tuple[list[Attempt], int]:
    """(attempts in the page's order, rows left out); PortalData when there are rows but none is readable."""
    if not isinstance(records, list):
        raise PortalData("không phải danh sách")
    attempts, skipped = [], 0
    for row in records:
        if not isinstance(row, dict):
            skipped += 1
            continue
        semester = str(row.get("semester") or "").strip()
        code = re.sub(r"\s+", "", str(row.get("code") or "")).upper()
        if not SEMESTER.fullmatch(semester) or not CODE.fullmatch(code):
            skipped += 1
            continue
        letter = " ".join(str(row.get("letter") or "").split())[:10] or None
        credits = _number(row.get("credits"), high=Decimal(60))
        class_id = " ".join(str(row.get("class_id") or "").split())[:20] or None
        attempts.append(Attempt(semester, code, " ".join(str(row.get("name") or "").split())[:200], credits, class_id,
                                _number(row.get("score_process")), _number(row.get("score_exam")),
                                letter.upper() if letter and letter.upper() in GRADES else letter))
    if records and not attempts:
        raise PortalData("không có dòng nào đọc được")
    return attempts, skipped


def by_course(attempts: list[Attempt]) -> dict[str, list[Attempt]]:
    """Each course code → its attempts, oldest term first."""
    courses: dict[str, list[Attempt]] = {}
    for attempt in sorted(attempts, key=lambda item: item.semester):
        courses.setdefault(attempt.code, []).append(attempt)
    return courses


def best(tries: list[Attempt]) -> Attempt | None:
    """The attempt with the highest letter (the latest of equals), or None when none has a letter of the scale."""
    graded = [attempt for attempt in tries if attempt.letter in GRADES]
    return min(reversed(graded), key=lambda attempt: GRADES.index(attempt.letter)) if graded else None


def _stop_pressed() -> bool:
    try:
        steps.checkpoint()
    except steps.Stopped:
        return True
    return False


def sis_run(operation: str, reading: str, wait: int = SIGN_IN_WAIT) -> dict:
    """``qldt.run(operation)`` for a ctt-sis page, waiting ``wait`` seconds for the sign-in when it is needed; Dừng
    while waiting raises ``Stopped`` (nothing was read). Also used by portal_program.py."""
    steps.report(reading)
    result = qldt.run(operation)
    if result.get("status") == "authentication_required" and wait:
        steps.report("Chờ bạn đăng nhập ctt-sis trong cửa sổ trình duyệt")
        turn = contextvars.copy_context()
        result = qldt.run(operation, wait, lambda: turn.run(_stop_pressed))
        if result.get("status") == "stopped":
            steps.checkpoint()  # raises Stopped: nothing was read
        else:
            steps.report(reading)
    return result


def read(wait: int = SIGN_IN_WAIT) -> tuple[list[Attempt] | None, str]:
    """(attempts, status) read from ctt-sis now; status "finished", "authentication_required", "busy", "timeout",
    "data", "mismatch" or "unavailable". A finished read is kept ``FRESH_SECONDS`` (``last``)."""
    result = sis_run("course_marks", READING, wait)
    status = result.get("status") or "unavailable"
    if status != "finished":
        return None, status
    try:
        attempts, skipped = parse(result.get("records"))
    except PortalData:
        return None, "data"
    _last.clear()
    _last.update(at=time.monotonic(), attempts=attempts, skipped=skipped)
    steps.detail(f"{len(by_course(attempts))} môn")
    return attempts, "finished"


def last() -> list[Attempt] | None:
    """The attempts of the latest read, while it is fresh."""
    if _last and time.monotonic() - _last["at"] <= FRESH_SECONDS:
        return _last["attempts"]
    return None


NOTES = {
    "authentication_required": f"Mình đã mở trang điểm ctt-sis trong cửa sổ trình duyệt và chờ {SIGN_IN_WAIT // 60} phút "
                               "nhưng chưa thấy bạn đăng nhập. Bạn đăng nhập trong cửa sổ đó (không gửi mật khẩu vào "
                               "chat) rồi gõ lại lệnh.",
    "busy": "Cửa sổ trình duyệt của cổng trường đang làm một việc khác. Bạn gõ lại lệnh sau ít phút.",
    "timeout": "Trang điểm ctt-sis không phản hồi, nên mình chưa đọc được điểm.",
    "data": "Trang điểm ctt-sis không có dòng điểm nào đúng dạng mình biết (học kỳ, mã học phần…), nên mình không dùng.",
    "mismatch": "Không thấy bảng điểm trên trang ctt-sis, nên mình không đọc gì.",
}
UNREADABLE = "Mình chưa đọc được bảng điểm trên ctt-sis lúc này."
SAVE_HINT = ("Mình chưa lưu gì vào hồ sơ. Muốn lưu điểm này (mỗi môn lấy lần điểm cao nhất) để tính CPA khi không đọc "
             "được cổng thì nhắn «lưu điểm vào hồ sơ»; bạn xem bản nháp rồi «chốt» mới ghi.")


def note(status: str) -> str:
    return NOTES.get(status, UNREADABLE)


def _show(value: Decimal | None) -> str:
    return "—" if value is None else format(value.normalize(), "f").replace(".", ",")


def _cell(text: str | None) -> str:
    return (text or "—").replace("|", "\\|")


def render(attempts: list[Attempt], skipped: int = 0, hint: str = SAVE_HINT) -> str:
    courses = by_course(attempts)
    retaken = {code: tries for code, tries in courses.items() if len(tries) > 1}
    lines = ["**Điểm từng môn** (ctt-sis, gồm cả các lần học lại)", "",
             "| Học kỳ | Mã HP | Tên | TC | Lớp | Điểm QT | Điểm thi | Điểm chữ | Ghi chú |",
             "|---|---|---|---|---|---|---|---|---|"]
    for attempt in sorted(attempts, key=lambda item: (item.semester, item.code), reverse=True):
        tries = courses[attempt.code]
        mark = ""
        if len(tries) > 1:
            mark = f"lần {tries.index(attempt) + 1}/{len(tries)}" + (", cao nhất" if best(tries) is attempt else "")
        lines.append(f"| {attempt.semester} | {attempt.code} | {_cell(attempt.title)} | {_show(attempt.credits)} "
                     f"| {_cell(attempt.class_id)} | {_show(attempt.process)} | {_show(attempt.exam)} "
                     f"| {_cell(attempt.letter)} | {mark} |")
    lines += ["", f"- {len(courses)} môn, {len(attempts)} lần học."]
    # Counted here: the answer model miscounted them from the table (52 for 54, 2026-12-24).
    kept = {code: best(tries) for code, tries in courses.items()}
    passed = [code for code, attempt in kept.items() if attempt is not None and attempt.letter != "F"]
    owed = [code for code, attempt in kept.items() if attempt is not None and attempt.letter == "F"]
    lines.append(f"- Đã qua (lần cao nhất từ D trở lên): {len(passed)} môn.")
    lines.append(f"- Còn điểm F, chưa qua: {len(owed)} môn" + (f" ({', '.join(owed)})." if owed else "."))
    if retaken:
        lines.append("- Học lại / học cải thiện: " + "; ".join(
            f"{code} (" + " → ".join(f"{item.semester} {item.letter or '—'}" for item in tries) + ")"
            for code, tries in retaken.items()) + ".")
    waiting = [code for code, tries in courses.items() if best(tries) is None]
    if waiting:
        lines.append("- Chưa có điểm chữ trong thang A+–F: " + ", ".join(waiting) + ".")
    if skipped:
        lines.append(f"- {skipped} dòng không đúng dạng (học kỳ hoặc mã học phần) nên không hiện.")
    lines += ["", ("Số liệu đọc trực tiếp từ trang, đối chiếu số dòng với ctt-sis nếu trang có nhiều trang. " + hint).rstrip()]
    return "\n".join(lines)


def command_answer() -> tuple[str, str]:
    """(text, status) of «/tiendo điểm»."""
    attempts, status = read()
    if attempts is None:
        return note(status), "needs_information"
    if not attempts:
        return "Trang điểm ctt-sis chưa có môn nào.", "done"
    return render(attempts, _last.get("skipped", 0)), "done"


def save_intent(attempts: list[Attempt]) -> tuple[Intent | None, str]:
    """(index_document intent, '') with one fact per course (its highest letter, title, credits), or (None, why)."""
    facts, left = [], []
    for code, tries in by_course(attempts).items():
        kept = best(tries)
        if kept is None:
            left.append(code)
            continue
        credits = next((item.credits for item in (kept, *reversed(tries)) if item.credits), None)
        facts.append(AcademicFact(code=code, title=kept.title or None, credits=credits, grade=kept.letter))
    if not facts:
        return None, "Chưa có môn nào có điểm chữ (A+–F) trên ctt-sis để lưu vào hồ sơ."
    if len(facts) > MAX_FACTS:
        return None, f"Bảng điểm có {len(facts)} môn, quá {MAX_FACTS} môn một bản nháp lưu được; mình chưa lưu gì."
    return Intent(action="index_document", continuation=False, facts=facts, query=PORTAL_MARKS), \
        ("Không lưu (chưa có điểm chữ A+–F): " + ", ".join(left) + "." if left else "")
