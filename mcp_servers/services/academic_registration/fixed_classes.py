"""Classes the student chose before the app plans the rest (owner, 2026-12-24).

A ticked main class (LT+BT, or BT with its lecture) or lab (TN) is kept: the app plans only what is left. The two
groups are separate, so a course whose main class is ticked and whose lab is not gets any lab that fits. Several ticks
in one group mean "one of these". The student's word wins over the wishes and over a full or closed class (they may
already have it); ``notes`` says so instead of dropping the class silently.
"""
from __future__ import annotations

from itertools import combinations

from mcp_servers.services.academic_registration import class_table


def kept(rows: list[dict], main_kinds: set, fixed) -> tuple[list[dict], list[dict]]:
    """The chosen (main classes, labs) of one course's rows. A chosen LT means the BT classes that go with it."""
    if not fixed:
        return [], []
    mains = [row for row in rows if row.get("kind") in main_kinds
             and (row["class_code"] in fixed or row.get("companion") in fixed)]
    exact = [row for row in mains if row["class_code"] in fixed]
    return exact or mains, [row for row in rows if row.get("kind") == "TN" and row["class_code"] in fixed]


def courses_with(courses: list[str], table: list[dict], fixed) -> list[str]:
    """The courses to plan: those named, and those of the chosen classes."""
    return list(dict.fromkeys([*courses, *(row["course_code"] for row in table
                                           if row["class_code"] in set(fixed) and row.get("course_code"))]))


def notes(courses, table: list[dict], fixed, avoid=()) -> list[str]:
    if not fixed:
        return []
    by_code = {row["class_code"]: row for row in table}
    found = [by_code[code] for code in fixed if code in by_code and by_code[code].get("course_code") in courses]
    said = []
    if found:
        said.append("Đã cố định theo lựa chọn của bạn: "
                    + ", ".join(f"{row['class_code']} ({row.get('course_code')} {row.get('kind') or ''})".replace(" )", ")") for row in found)
                    + "; các lớp còn lại app xếp.")
    missing = [code for code in fixed if code not in {row["class_code"] for row in found}]
    if missing:
        said.append("Không thấy trong thời khóa biểu các lớp muốn cố định: " + ", ".join(missing) + ".")
    for row in found:
        if class_table.is_closed(row):
            said.append(f"Lớp cố định {row['class_code']} đang ở trạng thái «{row.get('status')}» nên có thể không đăng ký mới được.")
        elif class_table.is_full(row):
            said.append(f"Lớp cố định {row['class_code']} đã đủ chỗ ({row['registered']}/{row['capacity']}).")
        if avoid and class_table.falls_in(row, by_code, avoid):
            said.append(f"Lớp cố định {row['class_code']} học vào khung bạn muốn tránh; vẫn giữ theo lựa chọn của bạn.")
    group = lambda row: (row.get("course_code"), row.get("kind") == "TN")
    alone = [row for row in found if sum(group(other) == group(row) for other in found) == 1]
    for left, right in combinations(alone, 2):
        if class_table.clash(left, right, by_code):
            said.append(f"Hai lớp bạn cố định trùng giờ nhau: {left['class_code']} ({left.get('course_code')}) và "
                        f"{right['class_code']} ({right.get('course_code')}). Hãy bỏ cố định một lớp.")
    return said


def any_left(courses, table: list[dict]) -> bool:
    """Whether some class of ``courses`` is still open for registration, a full one included (a seat may free up)."""
    return any(row.get("course_code") in courses and not class_table.is_closed(row) for row in table)


def choices(courses, table: list[dict]) -> list[dict]:
    """Every class of each course the student may keep, those open first: the list behind «Chọn lớp cố định»."""
    from mcp_servers.services.academic_registration import timetable_card  # it imports class_table too
    by_code = {row["class_code"]: row for row in table}
    listed = []
    for course in courses:
        rows = [row for row in table if row.get("course_code") == course]
        kinds = {row.get("kind") for row in rows}
        if not rows:
            continue
        shown = [row for row in rows if not (row.get("kind") == "LT" and "BT" in kinds)]  # an LT comes with its BT
        state = lambda row: ("closed" if class_table.is_closed(row) else "full" if class_table.is_full(row) else "open")
        first = lambda row: ((row["meetings"] or [{}])[0].get("weekday") or "T9", str((row["meetings"] or [{}])[0].get("clock") or ""))
        shown.sort(key=lambda row: ({"open": 0, "full": 1, "closed": 2}[state(row)], class_table.own_program(row), first(row)))
        listed.append({"course_code": course, "title": rows[0].get("title") or "", "classes": [
            {"class_code": row["class_code"], "kind": row.get("kind") or "", "lab": row.get("kind") == "TN", "state": state(row),
             "own_program": class_table.own_program(row), "note": row.get("note") or "",
             "seats": f"{row.get('registered') or 0}/{row['capacity']}" if row.get("capacity") else "",
             "schedule": timetable_card.schedule_text(row, by_code) or ""} for row in shown]})
    return listed
