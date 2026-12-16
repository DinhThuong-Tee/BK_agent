"""Class rows copied or OCR'd from QLĐT "Đăng ký lớp học phần" (Bước 1), and checks on a selection.

Rows follow the portal columns: #, Mã lớp, Ghi chú, Học phần ("EE6868 - Tên"), Loại lớp
("LT+BT (Offline)"), Lớp đi kèm, Số TC, Lịch học (Thứ "T5 (C)", Thời gian "Tiết 4-6" or
"08:00-10:00", Tuần "2-9,11-19", Địa điểm), Trạng thái, Trạng thái ĐK, Số lượng ĐK ("0/80").
A class with several meetings may have its cells on several lines; the i-th weekday, time and
week list are paired (when the counts of weekdays and week lists differ, the weeks are left unknown and
said on the row, not shifted). Two period rows compare by weekday, session (S/C), period range and teaching
weeks, which is what the portal prints. A period row against a clock row compares the clock times against
the period blocks of ``timeutil.PERIODS`` (the whole block, so a partial block can only be a possible clash).
"""
from __future__ import annotations

import re

CLASS_CODE = re.compile(r"(?<![\d/])(\d{6})(?![\d/])")
COURSE_CODE = re.compile(r"\b([A-Z]{2,4}\d{4}[A-Z]?)\b")
COURSE_HEADER = re.compile(r"Mã học phần\s*:\s*([A-Z]{2,4}\d{4}[A-Z]?)", re.I)
KIND = re.compile(r"(LT\s*\+\s*BT|DATN|TN|BT|LT)\s*\((?:Offline|Online)\)", re.I)
MEETING = re.compile(r"\b(T[2-7]|CN)\s*\(\s*([SC])\s*\)", re.I)
PERIODS = re.compile(r"Tiết\s*(\d{1,2})\s*[-–]\s*(\d{1,2})", re.I)
CLOCK = re.compile(r"\b(\d{1,2}):(\d{2})\s*[-–]\s*(\d{1,2}):(\d{2})\b")
SEATS = re.compile(r"\b(\d{1,4})\s*/\s*(\d{1,4})\b")
WEEK_TOKEN = re.compile(r"\d{1,2}(?:-\d{1,2})?(?:,\d{1,2}(?:-\d{1,2})?)*")


def week_list(token):
    """Week numbers of "2-9,11-18"; None when unreadable ("-", "0-5", "9-2"). Empty parts ("2-9,") are skipped."""
    weeks = set()
    for part in (part for part in token.split(",") if part.strip()):
        first, _, last = part.partition("-")
        try:
            start, end = int(first), int(last or first)
        except ValueError:
            return None
        if not 1 <= start <= end <= 60:
            return None
        weeks.update(range(start, end + 1))
    return sorted(weeks) or None


def _meetings(text):
    days = [(match.start(), match[1].upper(), match[2].upper()) for match in MEETING.finditer(text)]
    times = sorted([(match.start(), match.end(), {"periods": [int(match[1]), int(match[2])]}) for match in PERIODS.finditer(text)]
                   + [(match.start(), match.end(), {"clock": [f"{int(match[1]):02d}:{match[2]}", f"{int(match[3]):02d}:{match[4]}"]})
                      for match in CLOCK.finditer(text)], key=lambda item: item[0])
    weeks = []
    if times:
        # Week lists come after the first time cell; rooms (letters), seats (/) and credits (before) are skipped.
        rest = text[times[0][0]:]
        for start, end, _ in reversed(times):
            offset = start - times[0][0]
            rest = rest[:offset] + " " * (end - start) + rest[offset + end - start:]
        rest = re.sub(r"\s*,\s*", ",", re.sub(r"\s*[-–]\s*", "-", rest))
        for token in rest.split():
            if WEEK_TOKEN.fullmatch(token) and (parsed := week_list(token)):
                weeks.append(parsed)
    # Week lists are paired with weekdays by position: with a different count (an OCR'd cell lost) every later
    # meeting would get another meeting's weeks, so none is paired and the row says so (skills review A2).
    paired = len(weeks) == len(days)
    meetings = []
    for index, (_, weekday, session) in enumerate(days):
        meeting = {"weekday": weekday, "session": session}
        if index < len(times):
            meeting.update(times[index][2])
        if paired:
            meeting["weeks"] = weeks[index]
        elif weeks:
            meeting["weeks_unknown"] = True
        meetings.append(meeting)
    return meetings


def _issues(meetings):
    """What the row cannot tell: weeks not paired with the weekdays, a meeting without a readable time."""
    issues = []
    if any(meeting.get("weeks_unknown") for meeting in meetings):
        issues.append("số ô Tuần không khớp số buổi nên chưa rõ tuần học của từng buổi (coi như học mọi tuần)")
    for meeting in meetings:
        if not meeting.get("periods") and not meeting.get("clock"):
            issues.append(f"buổi {meeting['weekday']} không đọc được tiết hay giờ học nên chưa kiểm tra trùng lịch buổi này")
    return issues


def parse(text):
    """Class rows from pasted text: the timetable sheet layout (header with Mã_lớp, Mã_HP) when
    present, otherwise the QLĐT web table; lines before the first class code are headers."""
    from mcp_servers.services.academic_registration import timetable
    sheet = timetable.parse_text(text or "")
    if sheet:
        return sheet
    rows, current_course, block = [], None, None

    def close():
        if block is not None:
            rows.append(_row(block, current_course_for_block))

    current_course_for_block = None
    for line in (text or "").splitlines():
        header = COURSE_HEADER.search(line)
        if header:
            close()
            block = None
            current_course = header[1].upper()
            continue
        # A table row carries a class type "(Offline)" or a meeting "T5 (C)"; a chat sentence with codes does not.
        if CLASS_CODE.search(line) and (MEETING.search(line) or KIND.search(line)):
            close()
            block = line[CLASS_CODE.search(line).start():]
            current_course_for_block = current_course
        elif block is not None:
            block += "\n" + line
    close()
    unique = {}
    for row in rows:
        unique.setdefault(row["class_code"], row)
    return list(unique.values())


def _row(text, course_hint):
    found = CLASS_CODE.search(text)
    code = found[1]
    course = COURSE_CODE.search(text, found.end())
    kind = KIND.search(text)
    seats = list(SEATS.finditer(text))
    meetings = _meetings(text)
    row = {"class_code": code, "course_code": course[1] if course else course_hint,
           "kind": re.sub(r"\s+", "", kind[1]).upper() if kind else None, "meetings": meetings}
    if issues := _issues(meetings):
        row["issues"] = issues
    if seats:
        row["registered"], row["capacity"] = int(seats[-1][1]), int(seats[-1][2])
    return row


MAYBE = "maybe"  # _overlap: the two meetings may clash (a meeting whose time cannot be read exactly)


def _span(meeting):
    """(start, end, exact) clock times of a meeting: its clock cell, or its periods read in ``timeutil.PERIOD_TIMES``
    (each period has its own time, so both are exact). QLĐT numbers periods within the session, so an afternoon
    "Tiết 4-6" is tiết 10-12 of the day and an evening "Tiết 1-2" is tiết 13-14. None when it cannot be told
    (session unknown, periods outside the day, no time)."""
    from app.core.timeutil import period_span
    if meeting.get("clock"):
        return (*meeting["clock"], True)
    periods = meeting.get("periods")
    session = meeting.get("session")
    if not periods or session not in {"S", "C", "T"}:
        return None
    first, last = periods
    if session == "C" and last <= 6:
        first, last = first + 6, last + 6
    elif session == "T" and last <= 2:
        first, last = first + 12, last + 12
    elif session == "T" and first < 13:
        return None  # the evening has only tiết 13-14
    span = period_span(f"{first}-{last}")
    return (*span, True) if span else None


def _overlap(left, right):
    """True when the two meetings clash, MAYBE when they may, False when they do not (or cannot be compared:
    a meeting without a readable time is reported on its row instead)."""
    if left["weekday"] != right["weekday"]:
        return False
    if left.get("weeks") and right.get("weeks") and not set(left["weeks"]) & set(right["weeks"]):
        return False
    if left.get("periods") and right.get("periods"):
        (a, b), (c, d) = left["periods"], right["periods"]
        # An unknown session (unreadable Kíp, reported with the class) may be either: counted as a possible clash.
        same = left.get("session") == right.get("session") or None in (left.get("session"), right.get("session"))
        return same and a <= d and c <= b
    if left.get("clock") and right.get("clock"):
        (a, b), (c, d) = left["clock"], right["clock"]
        return a < d and c < b
    if not (left.get("periods") or left.get("clock")) or not (right.get("periods") or right.get("clock")):
        return False
    # A period row against a clock row (skills review A2: this used to be left to the portal, silently).
    one, other = _span(left), _span(right)
    if one is None or other is None:
        return MAYBE
    if not (one[0] < other[1] and other[0] < one[1]):
        return False
    return True if one[2] and other[2] else MAYBE


def is_full(row):
    return bool(row.get("capacity")) and row.get("registered", 0) >= row["capacity"]


# A Trạng_thái that closes the class. The exact words HUST uses are not documented; these are the plain ones
# (skills review #41). Folded: "Hủy lớp" → "huy lop".
# "Đóng"/"Khóa" count only at the start: folded "Hoạt động" ends in "dong".
_CLOSED = re.compile(r"\b(?:huy|ngung|tam dung)\b|^(?:lop\s+)?(?:da\s+)?(?:dong|khoa)\b")


def is_closed(row):
    from app.core.routing_text import fold
    return bool(_CLOSED.search(fold(str(row.get("status") or "").lower())))


def tn_pairs_with(tn, main, by_code):
    """A TN class named with a main class in Mã_lớp_kèm goes with that class only (skills review #40)."""
    companion = tn.get("companion")
    if not companion or companion == tn["class_code"] or companion not in by_code:
        return True
    return companion == main["class_code"]


def effective_meetings(row, by_code, skip=()):
    """A class's meetings plus those of its companion class (Mã_lớp_kèm, e.g. the LT of a BT).
    A companion listed in `skip` (the class it is compared with) is not added a second time."""
    companion = by_code.get(row.get("companion") or "")
    extra = companion["meetings"] if companion and companion["class_code"] not in {row["class_code"], *skip} else []
    return [*row["meetings"], *extra]


def _overlaps(left, right, by_code):
    # A TN class names its main class as companion: comparing the two must not compare the main class with itself.
    pair = {left["class_code"], right["class_code"]}
    return [_overlap(a, b) for a in effective_meetings(left, by_code, pair) for b in effective_meetings(right, by_code, pair)]


def clash(left, right, by_code):
    """The two classes certainly clash (a possible clash is not one: planning keeps such combinations)."""
    return any(found is True for found in _overlaps(left, right, by_code))


def possible_clash(left, right, by_code):
    """The two classes may clash (a period row against a clock row that the period blocks cannot settle)."""
    return any(found == MAYBE for found in _overlaps(left, right, by_code))


def check_selection(selected, table, registered=()):
    """Warnings for a planned selection: unknown codes, full classes, TN / LT-BT rules, clashes among the
    selection and with ``registered`` (rows with meetings of classes already registered that term)."""
    by_code = {row["class_code"]: row for row in table}
    warnings, chosen = [], []
    for item in selected:
        row = by_code.get(item["class_code"])
        if row is None:
            if table:
                warnings.append(f"{item['class_code']}: không có trong bảng lớp đã gửi; kiểm tra lại mã trên cổng.")
            continue
        if item.get("course_code") and row.get("course_code") and item["course_code"] != row["course_code"]:
            warnings.append(f"{item['class_code']}: bảng ghi học phần {row['course_code']}, không phải {item['course_code']}.")
        if is_full(row):
            warnings.append(f"{item['class_code']}: lớp đã đủ chỗ ({row['registered']}/{row['capacity']}).")
        if is_closed(row):
            warnings.append(f"{item['class_code']}: trạng thái lớp là “{row['status']}”; có thể không đăng ký được.")
        if row.get("issues"):
            warnings.append(f"{item['class_code']}: thời khóa biểu có ô không đọc được ({'; '.join(row['issues'])}); "
                            "kiểm tra trùng lịch của lớp này chưa chắc chắn, hãy xem lại lịch trên cổng.")
        chosen.append(row)
    for course in sorted({row["course_code"] for row in chosen if row.get("course_code")}):
        offered = {row["kind"] for row in table if row.get("course_code") == course}
        picked = [row for row in chosen if row.get("course_code") == course]
        kinds = {row["kind"] for row in picked}
        needs_tn = "TN" in offered or any(row.get("needs_tn") for row in table if row.get("course_code") == course)
        if needs_tn and "TN" not in kinds:
            warnings.append(f"{course}: học phần có lớp TN; cần chọn một lớp TN (chọn lớp TN trước, rồi lớp LT+BT/BT).")
        if offered & {"LT+BT", "BT"} and not kinds & {"LT+BT", "BT"}:
            warnings.append(f"{course}: chưa có lớp LT+BT hoặc BT.")
        if {"LT", "BT"} <= offered and "LT" in kinds:
            warnings.append(f"{course}: lớp LT và BT tách riêng; chỉ cần chọn lớp BT.")
    codes = {row["class_code"] for row in chosen}
    for row in chosen:
        companion = row.get("companion")
        if row.get("kind") == "TN" and companion and companion != row["class_code"] and companion in by_code and companion not in codes:
            warnings.append(f"{row['class_code']}: lớp TN này đi kèm lớp {companion} (Mã_lớp_kèm), chưa có trong lựa chọn.")
    for index, left in enumerate(chosen):
        for right in chosen[index + 1:]:
            if clash(left, right, by_code):
                warnings.append(f"Trùng lịch: {left['class_code']} và {right['class_code']}.")
            elif possible_clash(left, right, by_code):
                warnings.append(f"Có thể trùng lịch: {left['class_code']} và {right['class_code']} (một lớp ghi tiết, "
                                "một lớp ghi giờ); hãy so lại trên cổng.")
    codes_chosen = {row["class_code"] for row in chosen}
    for kept in registered:
        if kept.get("class_code") in codes_chosen:
            continue
        for row in chosen:
            if clash(row, kept, by_code):
                warnings.append(f"Trùng lịch với lớp đã đăng ký: {row['class_code']} và {kept['class_code']}.")
            elif possible_clash(row, kept, by_code):
                warnings.append(f"Có thể trùng lịch với lớp đã đăng ký: {row['class_code']} và {kept['class_code']}; "
                                "hãy so lại trên cổng.")
    return warnings


def meeting_text(meeting):
    time = (f"tiết {meeting['periods'][0]}-{meeting['periods'][1]}" if meeting.get("periods")
            else "–".join(meeting["clock"]) if meeting.get("clock") else "")
    weeks = ""
    if meeting.get("weeks"):
        weeks = " tuần " + compact_weeks(meeting["weeks"])
    session = {"S": "sáng", "C": "chiều", "T": "tối"}.get(meeting.get("session"), "(kíp chưa rõ)")
    return f"{meeting['weekday']} {session} {time}{weeks}".strip()


def compact_weeks(weeks):
    parts, start = [], None
    for index, week in enumerate(weeks):
        if start is None:
            start = week
        if index + 1 == len(weeks) or weeks[index + 1] != week + 1:
            parts.append(str(start) if start == week else f"{start}-{week}")
            start = None
    return ",".join(parts)


def cohort_tokens(text):
    """Cohort markers such as K70 or K70S in the student's message, used to prefer matching classes."""
    return sorted(set(re.findall(r"\bK\d{2}[A-Z]?\b", (text or "").upper())))


SESSION_WORDS = {"sang": "S", "chieu": "C", "toi": "T"}
SESSION_NAMES = {"S": "sáng", "C": "chiều", "T": "tối"}
_DAY = r"(?:thu\s+(?:[2-7]|hai|ba|tu|nam|sau|bay)|t[2-7]|chu nhat|cn)"
_SESSION = r"(?:buoi\s+)?(?:sang|chieu|toi)"
# One time span: "sáng thứ 7", "thứ 7 buổi sáng", "buổi tối", "thứ 7", "các buổi chiều thứ 2".
_SPAN = rf"(?:cac\s+)?(?:{_SESSION}(?:\s+(?:cac\s+)?{_DAY})?|{_DAY}(?:\s+{_SESSION})?)"
_AVOID = re.compile(rf"\b(?:dung|khong|tranh|ne|bo)\s+(?:muon\s+)?(?:(?:hoc|xep|chon|lay|co|lop|vao|o)\s+)*"
                    rf"({_SPAN}(?:\s*(?:,|va|hoac|voi|ca)\s*{_SPAN})*)")
_PREFER = re.compile(rf"\b(?:lop|hoc|sang)\s+(?:lop\s+)?(?:buoi\s+)?(sang|chieu|toi)\b")


def _day(text):
    folded = re.sub(r"^(?:thu\s+|t)", "", text.strip())
    return {"hai": "T2", "ba": "T3", "tu": "T4", "nam": "T5", "sau": "T6", "bay": "T7", "chu nhat": "CN", "cn": "CN"}.get(
        folded, f"T{folded}" if folded in "234567" and folded else None)


def time_wishes(text):
    """Spans the student does not want ("đừng học sáng thứ 7", "tránh buổi tối") and a session they want
    ("lớp buổi chiều") from one message, on folded text (skill_specs 7.2 avoid_slots, preferred session).
    Returns {"avoid": [(weekday or None, session or None)], "prefer": "S"/"C"/"T" or None}."""
    from app.core.routing_text import fold
    value = " ".join(fold(text or "").split())
    avoid = []
    for match in _AVOID.finditer(value):
        previous = None
        for span in re.finditer(rf"{_SPAN}", match[1]):
            session = next((SESSION_WORDS[word] for word in SESSION_WORDS if re.search(rf"\b{word}\b", span[0])), None)
            day = re.search(_DAY, span[0])
            if day and session is None and previous and previous[0] and previous[1]:
                session = previous[1]  # "chiều thứ 2, thứ 3": the session carries over to the next day
            item = previous = (_day(day[0]) if day else None, session)
            if item != (None, None) and item not in avoid:
                avoid.append(item)
    rest = _AVOID.sub(" ", value)
    prefer = _PREFER.search(rest)
    # "Đổi MI1114 sang lớp buổi chiều": the wish is for the courses named in that message, not every course.
    named = sorted(set(COURSE_CODE.findall((text or "").upper()))) if prefer else []
    return {"avoid": avoid, "prefer": SESSION_WORDS[prefer[1]] if prefer else None, "prefer_courses": named}


def wish_text(item):
    day, session = item
    return " ".join(part for part in (SESSION_NAMES.get(session, "") if session else "cả ngày", day or "mọi ngày") if part)


def falls_in(row, by_code, avoid):
    """Whether a class (with its companion's meetings) meets in one of the avoided spans."""
    return any((day is None or meeting.get("weekday") == day) and (session is None or meeting.get("session") == session)
               for meeting in effective_meetings(row, by_code) for day, session in avoid)


def distinct_options(found, limit=3):
    """Up to ``limit`` combinations, each as different as possible from those already picked."""
    picked = []
    for _ in range(min(limit, len(found))):
        rest = [option for option in found if option not in picked]
        sets = [{row["class_code"] for row in option} for option in picked]
        picked.append(max(rest, key=lambda option: min((len({row["class_code"] for row in option} - chosen) for chosen in sets),
                                                       default=0)))
    return picked


def clashing_pairs(options, by_code):
    """Course pairs no choice of classes can fit together: the reason no combination exists (7.2 A2)."""
    courses, pairs = sorted(options), []
    for index, first in enumerate(courses):
        for second in courses[index + 1:]:
            if not any(all(not clash(a, b, by_code) for a in left for b in right)
                       for left in options[first] for right in options[second]):
                pairs.append(f"{first} và {second}")
    return pairs


def plan_classes(courses, table, cohort=(), max_steps=50000, avoid=(), prefer=None, prefer_courses=()):
    """One clash-free choice per course: a main class (LT+BT, or BT when LT/BT are split; its
    companion's meetings count) plus a TN class when the course needs one. Full classes are skipped;
    classes whose note names the student's cohort are preferred; classes meeting in an ``avoid`` span are
    left out, and classes in the ``prefer`` session come first. Returns the chosen rows (TN first per course),
    up to three distinct ``options``, problems, and how many other clash-free combinations exist (counted up
    to 50)."""
    by_code = {row["class_code"]: row for row in table}
    problems, options = [], {}

    def wanted(row):
        """A main class of a course the preferred session is asked for, meeting only in that session."""
        return (bool(prefer) and row.get("kind") != "TN" and bool(row["meetings"])
                and (not prefer_courses or row.get("course_code") in prefer_courses)
                and all(m.get("session") == prefer for m in effective_meetings(row, by_code)))
    for course in courses:
        rows = [row for row in table if row.get("course_code") == course]
        if not rows:
            problems.append(f"{course}: không có trong thời khóa biểu.")
            continue
        kinds = {row.get("kind") for row in rows}
        needs_tn = "TN" in kinds or any(row.get("needs_tn") for row in rows)
        main_kinds = {"BT"} if {"LT", "BT"} <= kinds else kinds - {"TN"}
        mains = [row for row in rows if row.get("kind") in main_kinds and not is_full(row) and not is_closed(row)]
        if cohort:
            preferred = [row for row in mains if any(token in (row.get("note") or "").upper() for token in cohort)]
            mains = preferred or mains
        tns = [row for row in rows if row.get("kind") == "TN" and not is_full(row) and not is_closed(row)] if needs_tn else [None]
        if avoid and mains:
            kept = [row for row in mains if not falls_in(row, by_code, avoid)]
            kept_tns = [row for row in tns if row is None or not falls_in(row, by_code, avoid)]
            if not kept or not kept_tns:
                problems.append(f"{course}: mọi lớp {'TN ' if kept else ''}còn chỗ đều học vào "
                                + ", ".join(wish_text(item) for item in avoid) + "; chưa chọn được lớp tránh khung này.")
                continue
            mains, tns = kept, kept_tns
        if not mains:
            problems.append(f"{course}: không còn lớp {'/'.join(sorted(k for k in main_kinds if k))} còn chỗ.")
            continue
        if not tns:
            problems.append(f"{course}: cần lớp TN nhưng các lớp TN đều đã đủ chỗ.")
            continue
        free = lambda row: (row.get("capacity") or 0) - (row.get("registered") or 0)
        bundles = [[tn, main] if tn else [main] for main in sorted(mains, key=lambda row: (not wanted(row), -free(row)))
                   for tn in sorted(tns, key=lambda r: free(r) if r else 0, reverse=True)]
        bundles = [bundle for bundle in bundles if len(bundle) == 1 or tn_pairs_with(bundle[0], bundle[1], by_code)]
        options[course] = [bundle for bundle in bundles if len(bundle) == 1 or not clash(bundle[0], bundle[1], by_code)]
        if not options[course]:
            problems.append(f"{course}: mọi lớp TN đều trùng lịch với lớp chính hoặc đi kèm một lớp chính không còn chọn được.")
            del options[course]
    order = sorted(options, key=lambda course: len(options[course]))
    found, steps = [], 0

    def search(index, chosen):
        nonlocal steps
        if len(found) > 50 or steps > max_steps:
            return
        if index == len(order):
            found.append(list(chosen))
            return
        for bundle in options[order[index]]:
            steps += 1
            if all(not clash(row, other, by_code) for row in bundle for other in chosen):
                search(index + 1, [*chosen, *bundle])

    if order:
        search(0, [])
        if not found and steps > max_steps:
            # The search stopped early: "no combination" would be a claim the app has not checked (review F100).
            problems.append(f"Đã thử {max_steps} tổ hợp mà chưa tìm được tổ hợp không trùng lịch cho: " + ", ".join(order)
                            + "; có thể vẫn còn phương án. Hãy bớt học phần hoặc nhắn mã lớp cụ thể cho vài học phần.")
        elif not found:
            pairs = clashing_pairs(options, by_code)
            problems.append("Không tìm được tổ hợp lớp không trùng lịch cho: " + ", ".join(order) + "."
                            + (" Mọi lớp còn chỗ của " + "; ".join(pairs) + " đều trùng lịch nhau. Bạn có thể bỏ một học phần, "
                               "hoặc nhắn mã lớp cụ thể nếu chấp nhận học trùng một buổi." if pairs else ""))
    pool = found
    if prefer and found:
        # Every option keeps the wished session where it can (T-REG-12: options 2 and 3 went back to mornings).
        asked = lambda row: row.get("kind") != "TN" and (not prefer_courses or row.get("course_code") in prefer_courses)
        pool = [option for option in found if all(wanted(row) for row in option if asked(row))] or found
    selection = pool[0] if pool else []
    return {"selection": selection, "options": distinct_options(pool), "problems": problems,
            "alternatives": max(0, len(found) - 1), "truncated": steps > max_steps}


def plan_with_wishes(courses, table, cohort=(), wishes=None):
    """``plan_classes`` with the student's time wishes (``time_wishes``: avoid / prefer / prefer_courses), and the
    notes a preview shows: the plan's problems, then the wishes applied. Shared by the registration draft and the
    ``plan_classes`` API tool (MCP)."""
    wishes = wishes or {}
    plan = plan_classes(courses, table, cohort, avoid=[tuple(item) for item in wishes.get("avoid", [])],
                        prefer=wishes.get("prefer"), prefer_courses=tuple(wishes.get("prefer_courses") or ()))
    notes = list(plan["problems"])
    if wishes.get("prefer"):
        notes.append("Ưu tiên lớp buổi " + SESSION_NAMES[wishes["prefer"]]
                     + (" cho " + ", ".join(wishes["prefer_courses"]) if wishes.get("prefer_courses") else "") + ".")
    if wishes.get("avoid"):
        notes.append("Đã tránh: " + ", ".join(wish_text(tuple(item)) for item in wishes["avoid"]) + ".")
    return plan, notes
