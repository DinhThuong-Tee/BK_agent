"""CPA and accumulated credits computed from the courses the student saved (docs/lich_su/skill_expansion_plan.md 3.1): the
estimate behind the MCP tool ``estimate_progress`` and the fallback of /tiendo when the portal cannot be read (the
portal part is app/skill_runtime/academic_progress/portal_summary.py). Moved from app/skill_runtime/academic_progress/ on
2026-12-16 (docs/mcp_server_plan.md, bước 4c).

Every number comes from code. The letter → 4-point table and the averaging and rounding rules are read from the
published corpus (``input/``), in the section that is marked "hiện hành", and quoted with their article; without
them nothing is computed (refusal ``no_source``). The graph is only read, never written.

A course saved with only a 10-point score gets its letter from the same table's score bands (rounded to one decimal,
as the regulation says); courses linked as equivalents count once, with the best grade (the highest attempt is the
official one). Every course left out is named with the reason.

Not done yet (spec 3.1): GPA per term (the graph keeps no term per grade), retakes (one grade per course),
thresholds by cohort, credits left to graduate, hypothetical grades.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

from app.core.settings import settings
from mcp_servers.services.study_profile import private_graph

TABLE_HEADER = re.compile(r"^\|[^\n]*\bĐiểm chữ\s*\|\s*Điểm số\s*\|", re.MULTILINE)
SCORE_COLUMN = "Điểm học phần thang 10"  # "| 8,0 – 8,4 | … | B+ | 3,5 |": the rounded 10-point band of each letter
BAND = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*[–-]")
CPA_RULE = re.compile(r"Điểm trung bình tích lũy \(CPA\) là ([^\n]+)")
CREDITS_RULE = re.compile(r"Số TC tích lũy là ([^\n]+)")
ROUNDING = re.compile(r"làm tròn tới (\d+) chữ số thập phân")
ARTICLE = re.compile(r"^## (Điều [^\n]+?)(?:\s*\(tiếp[^)]*\))?\s*$", re.MULTILINE)
CURRENT = re.compile(r"^> Văn bản:[^\n]*\bhiện hành\b", re.MULTILINE)  # the corpus header of a regulation in force


class NoSource(LookupError):
    """The corpus has no current grade table or averaging rule: no number may be shown."""


@dataclass(frozen=True)
class Rules:
    points: dict[str, Decimal]
    places: int
    citations: tuple[str, ...]
    bands: tuple[tuple[Decimal, str], ...] = ()  # (lowest rounded 10-point score, letter), lowest first


@dataclass
class Report:
    cpa: Decimal | None
    cpa_raw: Decimal | None
    credits_attempted: Decimal
    credits_accumulated: Decimal
    counted: list[dict] = field(default_factory=list)
    excluded: list[dict] = field(default_factory=list)
    citations: tuple[str, ...] = ()


def _sections(folder: Path):
    for path in sorted(folder.glob("*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if CURRENT.search(text):
            yield path, text


def _article(text: str) -> str:
    found = ARTICLE.search(text)
    return found[1].strip() if found else "?"


def _number(text: str) -> Decimal | None:
    try:
        return Decimal(text.strip().replace(",", "."))
    except InvalidOperation:
        return None


def load_rules(folder: Path | None = None) -> Rules:
    """The grade table and the CPA rule from the current regulation; NoSource when either is missing."""
    folder = folder or settings.input_dir
    points, places, citations, bands = {}, None, [], []
    for _path, text in _sections(folder):
        if not points and TABLE_HEADER.search(text):
            header = TABLE_HEADER.search(text)
            columns = [cell.strip() for cell in text[header.start():text.index("\n", header.start())].strip("|").split("|")]
            letter, score = columns.index("Điểm chữ"), columns.index("Điểm số")
            ten = next((index for index, name in enumerate(columns) if name.startswith(SCORE_COLUMN)), None)
            for line in text[header.end():].splitlines()[2:]:
                if not line.startswith("|"):
                    break
                cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
                if len(cells) == len(columns) and _number(cells[score]) is not None:
                    points[cells[letter].upper()] = _number(cells[score])
                    low = BAND.match(cells[ten]) if ten is not None else None
                    if low and _number(low[1]) is not None:
                        bands.append((_number(low[1]), cells[letter].upper()))
            if points:
                citations.append(f"{_article(text)} (bảng quy đổi điểm chữ sang thang 4)")
        rule = CPA_RULE.search(text)
        if places is None and rule:
            rounding = ROUNDING.search(rule[1])
            if rounding:
                places = int(rounding[1])
                citations.append(f"{_article(text)} (CPA: trung bình theo tín chỉ, làm tròn {places} chữ số thập phân"
                                 + ("; số tín chỉ tích lũy chỉ đếm học phần đạt" if CREDITS_RULE.search(text) else "") + ")")
    if not points or places is None:
        raise NoSource("Kho tài liệu chưa có bảng quy đổi điểm hoặc quy tắc tính CPA hiện hành.")
    return Rules(points, places, tuple(citations), tuple(sorted(bands)))


def letter_of(score, rules: Rules) -> str | None:
    """The letter of a 10-point score: rounded to one decimal (half up), then the band it falls in; None without
    the bands or for a score outside 0–10."""
    value = _number(str(score)) if score is not None else None
    if value is None or not rules.bands or not Decimal(0) <= value <= Decimal(10):
        return None
    value = value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    found = [letter for low, letter in rules.bands if low <= value]
    return found[-1] if found else None


def saved_courses() -> list[dict]:
    """Course nodes of the private graph (read only): code, title, grade, credits."""
    with private_graph.connection() as conn:
        rows = conn.execute("SELECT id, data FROM nodes WHERE id LIKE 'course:%' ORDER BY id").fetchall()
        credit_rows = conn.execute("SELECT id, data FROM nodes WHERE id LIKE 'credits:%'").fetchall()
    other_credits = {row["id"].split(":", 1)[1]: json.loads(row["data"]).get("credits") for row in credit_rows}
    courses = []
    for row in rows:
        data = json.loads(row["data"])
        code = row["id"].split(":", 1)[1]
        courses.append({"code": code, "title": data.get("title"), "grade": data.get("grade"), "score": data.get("score"),
                        "equivalents": data.get("equivalents") or [],
                        "credits": data.get("credits") if data.get("credits") is not None else other_credits.get(code)})
    return courses


def _groups(courses: list[dict]) -> dict[str, str]:
    """Each course code → the code standing for its group of equivalent courses (linked either way)."""
    parent = {course["code"]: course["code"] for course in courses}

    def root(code):
        while parent.setdefault(code, code) != code:
            parent[code] = parent[parent[code]]
            code = parent[code]
        return code
    for course in courses:
        for other in course.get("equivalents") or []:
            parent[root(str(other).strip().upper())] = root(course["code"])
    return {course["code"]: root(course["code"]) for course in courses}


def compute(courses: list[dict], rules: Rules) -> Report:
    counted, excluded = [], []
    for course in courses:
        grade = str(course.get("grade") or "").strip().upper()
        credits = _number(str(course["credits"])) if course.get("credits") is not None else None
        from_score = None
        if not grade and course.get("score") is not None:
            # Saved with a 10-point score only (skills review A8: it used to be skipped without a word).
            grade = letter_of(course["score"], rules) or ""
            if not grade:
                excluded.append({"code": course["code"], "reason": f"điểm thang 10 “{course['score']}” chưa quy đổi được "
                                 "sang điểm chữ (kho tài liệu thiếu bảng khoảng điểm, hoặc điểm ngoài 0–10)"})
                continue
            from_score = course["score"]
        if not grade:
            continue  # a course saved only as a prerequisite or a plan, with no result: not part of the average
        if grade not in rules.points:
            excluded.append({"code": course["code"], "reason": f"điểm “{course.get('grade')}” không có trong bảng quy đổi"})
        elif credits is None or credits <= 0:
            excluded.append({"code": course["code"], "reason": "chưa có số tín chỉ"})
        else:
            counted.append({"code": course["code"], "title": course.get("title"), "grade": grade, "credits": credits,
                            "points": rules.points[grade], "score": from_score})
    # Equivalent (renamed, replacing) courses are one course: only the best attempt counts (skills review A8).
    group_of = _groups(courses)
    best = {}
    for item in counted:
        group = group_of.get(item["code"], item["code"])
        if group not in best or item["points"] > best[group]["points"]:
            best[group] = item
    for item in [item for item in counted if best[group_of.get(item["code"], item["code"])] is not item]:
        kept = best[group_of.get(item["code"], item["code"])]
        why = "học lại" if kept["code"] == item["code"] else f"tương đương {kept['code']}"
        excluded.append({"code": item["code"], "reason": f"{why}; chỉ tính lần điểm cao nhất ({kept['grade']})"})
    counted = [item for item in counted if best[group_of.get(item["code"], item["code"])] is item]
    attempted = sum((item["credits"] for item in counted), Decimal(0))
    accumulated = sum((item["credits"] for item in counted if item["grade"] != "F"), Decimal(0))
    raw = sum((item["credits"] * item["points"] for item in counted), Decimal(0)) / attempted if attempted else None
    rounded = raw.quantize(Decimal(1).scaleb(-rules.places), rounding=ROUND_HALF_UP) if raw is not None else None
    return Report(rounded, raw, attempted, accumulated, counted, excluded, rules.citations)


def _num(value: Decimal) -> str:
    text = format(value.normalize(), "f") if value == value.to_integral() else format(value, "f")
    return text.replace(".", ",")


NO_DATA = ("Hồ sơ học tập chưa có môn nào kèm điểm chữ và số tín chỉ, nên mình chưa tính được CPA. "
           "Bạn lưu bảng điểm trước, ví dụ “Lưu giúp mình: IT1110 điểm B+, 4 tín chỉ”, hoặc gửi ảnh bảng điểm vào chat.")
NO_SOURCE = ("Kho tài liệu chưa có bảng quy đổi điểm hoặc quy tắc tính CPA hiện hành, nên mình chưa tính CPA được. "
             "Bạn có thể hỏi Ban Đào tạo.")
UNREADABLE = "Mình chưa đọc được hồ sơ học tập lúc này, bạn thử lại sau ít phút nhé."


@dataclass(frozen=True)
class Words:
    """What the answer says about where the courses came from."""
    source: str
    which: str
    no_data: str
    attempts: str


SAVED = Words("tính từ dữ kiện bạn đã lưu", "đã lưu", NO_DATA,
              "- Mỗi môn lấy điểm đang lưu trong hồ sơ; app chưa lưu nhiều lần học của một môn. Các học phần đã lưu là "
              "tương đương nhau chỉ tính một lần, lấy điểm cao nhất.")
GIVEN = Words("tính từ các môn gửi kèm lời gọi", "gửi kèm", "Không môn nào trong courses tính được vào CPA.",
              "- Môn gửi nhiều lần (học lại) và các học phần tương đương nhau chỉ tính một lần, lấy điểm cao nhất.")


def answer(rules_folder: Path | None = None) -> tuple[str, str]:
    """(text, status) of /tiendo; status "done", "needs_information" or "unavailable" (no source)."""
    try:
        rules = load_rules(rules_folder)
    except NoSource:
        return NO_SOURCE, "unavailable"
    try:
        courses = saved_courses()
    except Exception:
        return UNREADABLE, "needs_information"
    return _text(compute(courses, rules), SAVED)


def answer_for(courses: list[dict], rules_folder: Path | None = None) -> tuple[str, str]:
    """``answer`` for the courses the caller sent (code, credits, grade or score, title, equivalents): an agent outside
    the app asking for its own user. Nothing saved on this computer is read."""
    try:
        rules = load_rules(rules_folder)
    except NoSource:
        return NO_SOURCE, "unavailable"
    return _text(compute(courses, rules), GIVEN)


def _text(report: Report, words: Words) -> tuple[str, str]:
    if report.cpa is None:
        text = words.no_data
        if report.excluded:
            text += "\n\nCác môn sau chưa được tính: " + "; ".join(f"{item['code']} ({item['reason']})" for item in report.excluded) + "."
        return text, "needs_information"
    lines = [f"**Tiến độ học tập** ({words.source}, không phải số liệu chính thức của Trường)", "",
             "| Mã HP | Tên | Điểm chữ | Tín chỉ | Điểm số |", "|---|---|---|---|---|"]
    lines += [f"| {item['code']} | {item['title'] or ''} | {item['grade']}"
              + (f" (từ điểm {_num(_number(str(item['score'])))})" if item.get("score") is not None else "")
              + f" | {_num(item['credits'])} | {_num(item['points'])} |" for item in report.counted]
    lines += ["", f"- **CPA: {_num(report.cpa)}** (trước khi làm tròn {_num(report.cpa_raw.quantize(Decimal('0.0001')))})",
              f"- Tín chỉ đã tính vào CPA: {_num(report.credits_attempted)}",
              f"- Tín chỉ tích lũy (môn đạt): {_num(report.credits_accumulated)}"]
    if report.excluded:
        lines += ["", "Các môn sau không được tính vào CPA: "
                  + "; ".join(f"{item['code']} ({item['reason']})" for item in report.excluded) + "."]
    lines += ["", "**Giả định**",
              f"- Mọi môn {words.which} đều được tính. Học phần không thuộc chương trình đào tạo (ví dụ GDTC, GDQP-AN) có thể "
              "không tính vào CPA; app chưa tự loại, bạn kiểm lại.",
              words.attempts,
              "- Môn chỉ có điểm thang 10 được quy đổi sang điểm chữ theo bảng khoảng điểm của quy chế (làm tròn một chữ "
              "số thập phân).",
              "- Làm tròn nửa lên (0,005 → 0,01).",
              "", "**Nguồn**", *(f"- {citation}" for citation in report.citations)]
    return "\n".join(lines), "done"
