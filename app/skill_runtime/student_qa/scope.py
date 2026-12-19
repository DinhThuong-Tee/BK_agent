"""The app's note about passages that hold for only some students, put after the question for the answer model.

Every official passage carries "> Áp dụng: <bậc>; khóa: …; chương trình: …". The model saw that line and still wrote the
rules of K68–K69 or of exchange students as if they held for everybody (faithfulness check of 2026-12-20: tn003, ng001),
so the narrow scopes are read here in code and named next to the question instead of being left for it to notice."""
from __future__ import annotations

import re

_HEADER = re.compile(r"^\[Nguồn: [^|\n]*? \| (?P<section>[^\n]*?)(?: \| Trang: https?://[^\]\s]+)?\]$", re.M)
_SCOPE = re.compile(r"^> Áp dụng: (?P<level>[^;\n]*); khóa: (?P<cohort>[^;\n]*); chương trình: (?P<programme>[^\n]*)$", re.M)
_COHORT = re.compile(r"\bK\d{2}\b|lưu học sinh|\bNCS\b")
# Programme texts that do not narrow anything for a full-time undergraduate, or only point to an article.
_BROAD = re.compile(r"(?:không nêu riêng|theo (?:Điều|mục) .*|văn bản nhà nước.*|sinh viên Đại học Bách khoa Hà Nội.*"
                    r"|(?:đại học )?(?:hình thức |hệ )?chính quy(?: văn bằng thứ nhất)?(?: \([^)]*\))?(?:; .*)?)\.?")
SECTION_CHARS = 110


def narrow_scope(passage: str) -> str:
    """"K68–K69 (…); chính quy, trừ ngành Ngôn ngữ Anh" for a passage limited to some students, "" for a general one."""
    match = _SCOPE.search(passage)
    if match is None:
        return ""
    level, cohort, programme = (match[name].strip() for name in ("level", "cohort", "programme"))
    parts = []
    if not re.search(r"\bđại học\b", level):
        parts.append(f"bậc {level}")
    if _COHORT.search(cohort):
        parts.append(re.sub(r"[\[\]']", "", cohort))
    if not _BROAD.fullmatch(programme):
        parts.append(programme.rstrip("."))
    return "; ".join(parts)


def scope_note(context: str) -> str:
    """The note for the passages of ``context`` ("" when all of them are general)."""
    headers = list(_HEADER.finditer(context))
    by_scope: dict[str, list[str]] = {}
    for index, header in enumerate(headers):
        end = headers[index + 1].start() if index + 1 < len(headers) else len(context)
        scope = narrow_scope(context[header.end():end])
        if scope:
            section = header["section"].strip()
            section = section if len(section) <= SECTION_CHARS else section[:SECTION_CHARS].rstrip() + "…"
            by_scope.setdefault(scope, []).append(f"“{section}”")
    if not by_scope:
        return ""
    lines = "\n".join(f"- Chỉ áp dụng cho {scope}: {', '.join(dict.fromkeys(sections))}" for scope, sections in by_scope.items())
    return ("\n(Ghi chú của hệ thống: các đoạn dưới đây chỉ áp dụng cho một phần sinh viên. Dùng ý nào của đoạn nào thì ghi "
            "phạm vi của đoạn đó ngay trong câu nêu ý đó, kể cả câu kết luận mở đầu. Đoạn nào không dùng thì bỏ qua, không "
            f"liệt kê phạm vi.\n{lines})")
