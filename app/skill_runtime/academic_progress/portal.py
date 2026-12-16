"""/tiendo from QLĐT: the school's own per-term summary (GPA, CPA, credits, warnings), read only.

Source: the API behind "Bảng điểm cá nhân tổng hợp" (qldt.hust.edu.vn/students/learn/personal-transcript), read in
the student's signed-in Chrome window (``qldt_portal``). Only fields matched to a column of that page are kept; the
portal writes -1 for "no data", shown as "—". The student's name is not kept. Nothing is saved: each /tiendo reads
the portal again.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

from app.core.clock import LOCAL_TZ

SEMESTER = re.compile(r"\d{5}")
NONE = "—"


class PortalData(ValueError):
    """The portal answered, but not with the per-term list this code knows."""


@dataclass(frozen=True)
class Term:
    semester: str
    gpa: Decimal | None
    cpa: Decimal | None
    conduct: int | None            # tpa: Điểm rèn luyện
    accumulated: int | None        # cumulateCredit: TC tích lũy
    owed: int | None               # _oweCredit: TC nợ trong kỳ
    registered: int | None         # registerCredit: TC đã ĐK
    warning: int | None            # warningLevel: Mức cảnh báo
    reasons: tuple[str, ...]       # decisionWarningReasons
    updated: datetime | None       # lastUpdate (ms)


def _value(raw, kind):
    """A portal number, or None for -1, null and anything that is not a number."""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        number = Decimal(str(raw))
    except InvalidOperation:
        return None
    if number == -1 or not number.is_finite():
        return None
    if kind is int:
        return int(number) if number == number.to_integral() else None
    return number


def _reasons(raw) -> tuple[str, ...]:
    if not isinstance(raw, list):
        return ()
    found = []
    for item in raw:
        if isinstance(item, dict):
            item = item.get("name") or item.get("reason") or item.get("description") or ""
        text = " ".join(str(item).split())
        if text:
            found.append(text)
    return tuple(found)


def parse(body: str) -> list[Term]:
    """The terms in the portal's answer, newest first; PortalData when it is not the expected list."""
    try:
        rows = json.loads(body)
    except (TypeError, ValueError):
        raise PortalData("không phải JSON") from None
    if not isinstance(rows, list):
        raise PortalData("không phải danh sách học kỳ")
    terms = []
    for row in rows:
        if not isinstance(row, dict) or not SEMESTER.fullmatch(str(row.get("semester") or "")):
            continue
        stamp = _value(row.get("lastUpdate"), int)
        try:
            updated = datetime.fromtimestamp(stamp / 1000, LOCAL_TZ) if stamp else None
        except (OverflowError, OSError, ValueError):
            updated = None
        terms.append(Term(str(row["semester"]), _value(row.get("gpa"), Decimal), _value(row.get("cpa"), Decimal),
                          _value(row.get("tpa"), int), _value(row.get("cumulateCredit"), int),
                          _value(row.get("_oweCredit"), int), _value(row.get("registerCredit"), int),
                          _value(row.get("warningLevel"), int), _reasons(row.get("decisionWarningReasons")), updated))
    if rows and not terms:
        raise PortalData("không có học kỳ nào đọc được")
    return sorted(terms, key=lambda term: term.semester, reverse=True)


def _show(value) -> str:
    if value is None:
        return NONE
    return format(value, "f").replace(".", ",") if isinstance(value, Decimal) else str(value)


def render(terms: list[Term]) -> str:
    # The newest term is often still in progress, with no CPA yet (the portal's -1): the headline takes the latest
    # term that has one, and says the newer term apart (skills review A9).
    latest = next((term for term in terms if term.cpa is not None and term.cpa >= 0), terms[0])
    updated = max((term.updated for term in terms if term.updated), default=None)
    head = [f"CPA {_show(latest.cpa)}"] + ([f"{latest.accumulated} TC tích lũy"] if latest.accumulated is not None else [])
    lines = ["**Tiến độ học tập** (Cổng QLĐT, bảng điểm cá nhân tổng hợp"
             + (f", cập nhật {updated:%d/%m/%Y}" if updated else "") + ")", "",
             f"- **Sau học kỳ {latest.semester}: " + " · ".join(head) + "**"]
    if latest is not terms[0]:
        current = terms[0]
        lines.append(f"- Học kỳ {current.semester}: chưa có CPA trên cổng (có thể đang học)"
                     + (f"; đã đăng ký {current.registered} TC" if current.registered is not None else ""))
    lines += ["",
              "| Học kỳ | GPA | CPA | Điểm rèn luyện | TC tích lũy | TC nợ trong kỳ | TC đã ĐK | Cảnh báo |",
              "|---|---|---|---|---|---|---|---|"]
    lines += [f"| {term.semester} | {_show(term.gpa)} | {_show(term.cpa)} | {_show(term.conduct)} | {_show(term.accumulated)} "
              f"| {_show(term.owed)} | {_show(term.registered)} | "
              + (f"Mức {term.warning}" if term.warning is not None else NONE) + " |" for term in terms]
    warned = [term for term in terms if term.warning or term.reasons]
    if warned:
        lines += ["", "**Cảnh báo học tập**"]
        lines += [f"- Học kỳ {term.semester}: " + (f"mức {term.warning}" if term.warning is not None else "có cảnh báo")
                  + ("; lý do: " + "; ".join(term.reasons) if term.reasons else "") for term in warned]
    lines += ["", f"Ô “{NONE}”: cổng không có số liệu. Số liệu đọc trực tiếp từ cổng, app không lưu lại."]
    return "\n".join(lines)
