"""Canonical identifiers shared by chat, portal, and private graph paths."""

import re
import unicodedata

SEMESTER = re.compile(r"20\d{2}[1-3]")
SEMESTER_HINT = "Học kỳ ghi theo mã 5 chữ số, ví dụ 20261 (kỳ 1 năm học 2026–2027), hoặc “kỳ 1 năm 2026”."


def semester_code(value) -> str | None:
    """HUST term code ``20xxk`` (k = 1, 2, 3 = hè) from "20261", "2026.1", "kỳ 1 năm 2026", "HK2 2026-2027";
    None when the text names no year and term (a bare "Học kỳ 1" cannot be placed in a year)."""
    if value is None:
        return None
    text = unicodedata.normalize("NFD", str(value)).encode("ascii", "ignore").decode().lower().replace("đ", "d").strip()
    joined = re.fullmatch(r"(20\d{2})\s*[./ -]?\s*([1-3])", text)
    if joined:
        return joined[1] + joined[2]
    term = re.search(r"(?:hoc ky|hk|ky)\s*([1-3])\b", text)
    term = term[1] if term else ("3" if re.search(r"(?:hoc ky|ky)\s*he\b", text) else None)
    year = re.search(r"\b(20\d{2})\b", text)
    return year[1] + term if term and year else None


def normalize_code(code: str) -> str:
    """Treat case, spaces and separator hyphens as presentation differences."""
    if not isinstance(code, str):
        raise ValueError("Mã học phần/mã lớp phải là chuỗi.")  # noqa: TRY004 - caller treats bad codes uniformly
    value = re.sub(r"[\s-]+", "", code).upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9._]{1,29}", value):
        raise ValueError("Mã học phần/mã lớp chỉ gồm chữ, số, dấu chấm hoặc gạch dưới.")
    return value
