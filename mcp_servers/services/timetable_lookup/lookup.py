"""/tkb: look a class or a course up in the semester timetable file (docs/lich_su/skill_expansion_plan.md 3.2); with a day or
a week and no code («/tkb tuần 12», /homnay) it shows the classes saved on this computer instead (saved_days.py).

Read only: the file in data/tkb/ is read through academic_registration.timetable; nothing is registered, saved or
fetched from the portal. Cell values are shown as they are in the file and never followed as instructions.
"""
from __future__ import annotations

import re
from pathlib import Path

from app.core import school_calendar
from app.core.clock import now_local
from app.core.routing_text import fold
from app.core.timeutil import period_span
from app.skill_runtime.academic_registration import task_registration
from mcp_servers.services.academic_registration import timetable
from mcp_servers.services.timetable_lookup import compare, saved_days

LIMIT = 15
CLASS = re.compile(r"(?<![\w.])\d{6}(?![\w.])")
COURSE = re.compile(r"(?<![\w.])[A-Za-z]{2,4}\d{3,4}[A-Za-z]?(?![\w.])")
SEMESTER = re.compile(r"(?<![\w.])(20\d{2})\.?([123])(?![\w.])")
WEEKDAY = re.compile(r"(?i)\b(?:thứ|thu|t)\s*([2-7])\b|\b(cn|chủ nhật|chu nhat)\b")
SESSION = re.compile(r"(?i)\b(sáng|chiều|chieu|tối)\b")
# Không dấu, «toi» cũng là «tôi» và «sang» là «sang» (qua): «IT1110 cho toi xem» không lọc buổi tối. Chỉ là buổi
# khi đứng sau «buoi/ca», sau thứ («t3 toi») hoặc ngay sau mã lớp/học phần («IT1110 toi»).
SESSION_FOLDED = re.compile(r"(?i)(?:\b(?:buoi|ca)|\b(?:thu|t)\s*[2-7]|\bcn|\d[a-z]?)\s+(sang|toi)\b")
SESSION_CODE = {"sang": "S", "chieu": "C", "toi": "T"}
SESSION_NAME = {"S": "sáng", "C": "chiều", "T": "tối"}
USAGE = "mã lớp 6 số hoặc mã học phần, có thể thêm kỳ, thứ, buổi, ví dụ «IT1110 kỳ 20261 chiều»"
DISCLAIMER = "Trạng thái và số chỗ theo file TKB lúc tải, không phải số chỗ trực tiếp trên cổng QLĐT."


def parse(args: str) -> dict:
    semester = SEMESTER.search(args)
    rest = SEMESTER.sub(" ", args)
    weekday = WEEKDAY.search(rest)
    session = SESSION.search(rest) or SESSION_FOLDED.search(rest)
    folded = timetable.key(session[1]) if session else None
    return {"semester": "".join(semester.groups()) if semester else None,
            "classes": CLASS.findall(rest),
            "courses": [code.upper() for code in COURSE.findall(rest)],
            "weekday": ("CN" if weekday[2] else f"T{weekday[1]}") if weekday else None,
            "session": SESSION_CODE.get(folded) if folded else None}


ROMAN = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6"}


def _words(text) -> list[str]:
    return [ROMAN.get(word, word) for word in re.findall(r"[a-z0-9]+", fold(str(text)))]


def codes_by_name(rows: list[dict], text: str) -> list[str]:
    """Course codes of the names ``text`` says, without diacritics: «bóng đá 1 2» → Bóng đá 1 and Bóng đá 2; a name
    with no number means all of its numbers. The longest name wins («Chuyên sâu Bóng đá 3» is not «Bóng đá»). A name
    of one short word («Toán») is left out: it is too likely an ordinary word of the question."""
    courses: dict[tuple, dict[str, list[str]]] = {}
    for row in rows:
        words, code = _words(row.get("title") or ""), row.get("course_code")
        number = words.pop() if len(words) > 1 and words[-1].isdigit() else ""
        if not code or not words or (len(words) == 1 and len(words[0]) < 5):
            continue
        codes = courses.setdefault(tuple(words), {}).setdefault(number, [])
        if code not in codes:
            codes.append(code)
    said = _words(text)
    used: set[int] = set()
    found: list[tuple[int, list[str]]] = []
    for name in sorted(courses, key=len, reverse=True):
        size = len(name)
        for start in range(len(said) - size + 1):
            if tuple(said[start:start + size]) != name or used.intersection(range(start, start + size)):
                continue
            used.update(range(start, start + size))
            numbers, at = [], start + size
            while at < len(said):
                if said[at].isdigit() and len(said[at]) == 1:
                    numbers.append(said[at])
                elif not (numbers and said[at] in {"va", "voi"}):
                    break
                at += 1
            wanted = numbers or sorted(courses[name])
            found.append((start, [code for number in wanted for code in courses[name].get(number, [])]))
    return list(dict.fromkeys(code for _, codes in sorted(found) for code in codes))


def _first(found: list[dict], courses: list[str]) -> list[dict]:
    """The LIMIT classes shown; several courses share the places, so a course of two classes is not pushed out."""
    if len(courses) < 2 or len(found) <= LIMIT:
        return found[:LIMIT]
    share = max(1, LIMIT // len(courses))
    seen: dict[str, int] = {}
    picked = []
    for index, row in enumerate(found):
        code = row.get("course_code")
        seen[code] = seen.get(code, 0) + 1
        if seen[code] <= share:
            picked.append(index)
    picked = picked[:LIMIT]
    picked += [index for index in range(len(found)) if index not in picked][:LIMIT - len(picked)]
    return [found[index] for index in sorted(picked)]


def _wanted(row: dict, query: dict) -> bool:
    meetings = row.get("meetings") or []
    if query["weekday"] and not any(meeting.get("weekday") == query["weekday"] for meeting in meetings):
        return False
    if query["session"] and not any(meeting.get("session") == query["session"]
                                    and (not query["weekday"] or meeting.get("weekday") == query["weekday"])
                                    for meeting in meetings):
        return False
    return True


def find(rows: list[dict], query: dict) -> list[dict]:
    """Rows for the codes asked; a lab class (TN) brings its main class along (Mã_lớp_kèm, RS 11 #40)."""
    by_code = {row["class_code"]: row for row in rows}
    found = []
    for row in rows:
        if row["class_code"] in query["classes"] or (row.get("course_code") in query["courses"]):
            if _wanted(row, query):
                found.append(row)
    for row in list(found):
        companion = row.get("companion")
        if companion and companion in by_code and by_code[companion] not in found:
            found.insert(found.index(row), by_code[companion])
    return found


def _cell(value) -> str:
    return str(value or "").replace("|", "/").replace("\n", " ").strip()


def _weeks(meeting: dict) -> str:
    weeks = meeting.get("weeks")
    if not weeks:
        return "?" if meeting.get("weeks_unknown") else ""
    spans, start = [], weeks[0]
    for previous, current in zip(weeks, weeks[1:] + [None]):
        if current is None or current != previous + 1:
            spans.append(str(start) if start == previous else f"{start}-{previous}")
            start = current
    return ",".join(spans)


def _time(meeting: dict) -> str:
    if meeting.get("clock"):
        return "–".join(meeting["clock"])
    if meeting.get("periods"):
        # The clock time of the periods on the whole-day scale (CTT table; an afternoon "tiết 4-6" is 15:05–17:30).
        span = period_span(task_registration.day_block(meeting))
        return "tiết " + "–".join(map(str, meeting["periods"])) + (f" ({span[0]}–{span[1]})" if span else "")
    return SESSION_NAME.get(meeting.get("session"), "")


def _dates(meeting: dict, year) -> str:
    """" (08/09–29/12)": the first and last meeting of the weeks in the school year, when it is known."""
    weekday = task_registration.WEEKDAYS.get(str(meeting.get("weekday", "")).upper())
    series = school_calendar.class_series(year, meeting["weeks"], [weekday]) if year and meeting.get("weeks")         and weekday is not None else None
    return f" ({series.first:%d/%m}–{series.last:%d/%m})" if series else ""


def table(rows: list[dict], year=None) -> list[str]:
    lines = ["| Mã lớp | Mã HP | Tên HP | Loại | Thứ | Giờ | Tuần | Phòng | Trạng thái | Đã ĐK/Tối đa |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for row in rows:
        seats = f"{row['registered']}/{row['capacity']}" if "capacity" in row else ""
        meetings = row.get("meetings") or [{}]
        for index, meeting in enumerate(meetings):
            head = [row["class_code"], row.get("course_code"), row.get("title"), row.get("kind")] if index == 0 else ["", "", "", ""]
            tail = [row.get("status"), seats] if index == 0 else ["", ""]
            lines.append("| " + " | ".join(_cell(value) for value in [*head, meeting.get("weekday"), _time(meeting),
                                                                      _weeks(meeting) + _dates(meeting, year),
                                                                      meeting.get("room"), *tail]) + " |")
    return lines


ASK_CODE = f"Bạn muốn tra lớp nào (mã lớp 6 số) hay học phần nào (như IT1110)? Cú pháp: {USAGE}."
REGISTER_HINT = "Muốn đăng ký lớp thì nhắn «đăng ký lớp <mã lớp>»; app sẽ lập bản nháp chờ bạn xác nhận."
NO_FILE = "Máy chạy BK-Agent chưa có file thời khóa biểu cần tra."


def answer(args: str, folder: Path | None = None) -> tuple[str, str]:
    """(text, status) of /tkb; status "done" or "needs_information"."""
    if compare.asks(args or ""):  # «/tkb đối chiếu»: the saved classes against the term's file, read only
        return compare.answer(args or "", parse(args or "")["semester"], folder)
    found = _in_file(args or "", folder, timetable.SEND_FILE, [REGISTER_HINT])
    if found is not None:
        return found
    saved = saved_days.answer(args or "")  # «/tkb hôm nay», «/tkb tuần 12»: the timetable saved on this computer
    if saved is not None:
        return saved
    return f"{ASK_CODE} Xem lịch học đã lưu theo ngày hay tuần: {saved_days.USAGE}.", "needs_information"


def answer_from_file(args: str, folder: Path | None = None) -> tuple[str, str]:
    """``answer`` from the university's timetable file only, for an agent outside the app: «hôm nay», «tuần 12» and
    «đối chiếu» would read the classes the student saved here, so they are not understood."""
    found = _in_file(args or "", folder, NO_FILE, [])
    return found or (f"{ASK_CODE} Lịch học theo ngày của người dùng của bạn: gọi classes_on với events.", "needs_information")


def _in_file(args: str, folder: Path | None, no_file: str, last_lines: list[str]) -> tuple[str, str] | None:
    """The classes of the codes or course names in ``args`` from the term's file; None when it names none."""
    query = parse(args)
    by_name = False
    if not query["classes"] and not query["courses"]:
        known, _ = timetable.load(folder, query["semester"])
        query["courses"] = codes_by_name(known, SEMESTER.sub(" ", args))
        by_name = bool(query["courses"])
    if not query["classes"] and not query["courses"]:
        return None
    rows, name = timetable.load(folder, query["semester"])
    if not name:
        note = timetable.missing_term_note(query["semester"], folder)
        term = f" kỳ {query['semester']}" if query["semester"] else ""
        return f"{note or f'Mình chưa có thời khóa biểu{term}.'} {no_file}", "needs_information"
    if not rows:
        return (timetable.unreadable_note(query["semester"], folder)
                or f"File thời khóa biểu {name} không đọc được lớp nào."), "needs_information"
    term = query["semester"] or timetable.file_term((folder or timetable.FOLDER) / name) or "?"
    found = find(rows, query)
    codes = ", ".join(query["classes"] + query["courses"])
    filters = " ".join(filter(None, [query["weekday"], SESSION_NAME.get(query["session"])]))
    if not found:
        return (f"Không thấy {codes}{' (' + filters + ')' if filters else ''} trong TKB kỳ {term} (file {name}). "
                "Bạn kiểm tra lại mã lớp hoặc mã học phần nhé."), "needs_information"
    shown = _first(found, query["courses"])
    year = school_calendar.year_of_term(term)
    lines = [f"**Thời khóa biểu kỳ {term}**: {codes}{' — ' + filters if filters else ''} (file {name})"]
    today = now_local().date()
    if year and year.week_of(today):
        lines.append(f"Hôm nay {today:%d/%m/%Y} là tuần {year.week_of(today)} của năm học {year.name}; cột Tuần là tuần "
                     "năm học, trong ngoặc là ngày buổi đầu và buổi cuối.")
    if by_name or len(query["courses"]) > 1:
        titles = {row.get("course_code"): row.get("title") for row in found}
        counts = [f"{titles[code]} ({code}): {sum(row.get('course_code') == code for row in found)} lớp"
                  for code in query["courses"] if code in titles]
        lines += ["", "; ".join(counts) + "."]
    lines += ["", *table(shown, year)]
    if len(found) > LIMIT:
        lines += ["", f"Còn {len(found) - LIMIT} lớp nữa chưa hiện; thêm thứ hoặc buổi để lọc, ví dụ «{codes} thứ 3 chiều»."]
    issues = [f"{row['class_code']}: {issue}" for row in shown for issue in row.get("issues", [])]
    if issues:
        lines += ["", "Ô không đọc được trong file: " + "; ".join(issues) + "."]
    if not query["semester"]:
        lines += ["", f"Bạn không nêu kỳ nên mình dùng file mới nhất (kỳ {term})."]
    lines += ["", DISCLAIMER, *last_lines]
    return "\n".join(lines), "done"
