"""An attached file of a school page as text: PDF, Word, Excel or PowerPoint, the old Office formats too.

What a file is comes from its bytes: a link ends in anything, and a Drive link names no type. Tables stay rows of
Markdown, so a passage repeats their header and a row can be looked up (lookup.py). Nothing in a file is run.
"""
from __future__ import annotations

import zipfile
from io import BytesIO
from typing import Callable
from xml.etree import ElementTree

from fastapi import HTTPException

from app.core.documents import ooxml
from app.core.documents.ooxml import Unreadable
from app.skill_runtime.student_qa.school_updates import extract
from app.skill_runtime.study_projects import legacy_office, project_documents

SUFFIXES = (".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt")
MAX_CHARS = 2_000_000  # a list of 155 pages is about 900,000
CUT = "\n\n[Tệp dài quá nên app chỉ đọc tới đây.]"
NOT_A_FILE = "Không tải được dưới dạng PDF, Word, Excel hay PowerPoint (tệp có thể cần đăng nhập)."
_OPEN = {"word/document.xml": "docx", "xl/workbook.xml": "xlsx", "ppt/presentation.xml": "pptx"}
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def kind(data: bytes) -> str:
    """pdf | docx | xlsx | pptx | doc | xls | ppt, or "" for anything else (a web page, a picture, an archive)."""
    if data[:1024].lstrip().startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(legacy_office.MAGIC):
        try:
            found = legacy_office.kind_of(data)
        except legacy_office.LegacyError:  # a password, named when it is read
            return "doc"
        return found if found in ("doc", "xls", "ppt") else ""
    if data.startswith(b"PK"):
        try:
            with zipfile.ZipFile(BytesIO(data)) as archive:
                names = set(archive.namelist())
        except (zipfile.BadZipFile, ValueError, OSError):
            return ""
        return next((found for name, found in _OPEN.items() if name in names), "")
    return ""


def text(data: bytes, tell: Callable[[str], None] = lambda _: None) -> tuple[str, bool]:
    """The text of the file and whether any of it was read from a picture; Unreadable says why there is none."""
    found = kind(data)
    if not found:
        raise Unreadable(NOT_A_FILE)
    if found == "pdf":
        return extract.pdf_text(data, tell)
    try:
        if found == "docx":
            read = _word(data)
        elif found in ("xlsx", "xls"):
            read = _sheets(project_documents.workbook("tep." + found, data))
        else:  # ``enough``: a long file is cut here, not refused there
            read = project_documents.extract_document("tep." + found, data, enough=MAX_CHARS).replace("\f", "\n\n")
    except HTTPException as refused:
        raise Unreadable(str(refused.detail)) from None
    read = legacy_office.from_tcvn3(read)
    return (read if len(read) <= MAX_CHARS else read[:read.rfind("\n", 0, MAX_CHARS)] + CUT), False


def table(rows: list[list[str]]) -> str:
    """``rows`` as a Markdown table. The lines above its header (a title over one cell) stay lines of text."""
    rows = [[" ".join(value.replace("|", "/").split()) for value in row] for row in rows]
    rows = [row for row in rows if any(row)]
    lines = []
    while rows and sum(map(bool, rows[0])) < 2:
        lines.append(next(filter(None, rows.pop(0))))
    width = max(map(len, rows), default=0)
    made = ["| " + " | ".join(row + [""] * (width - len(row))) + " |" for row in rows]
    return "\n".join([*lines, *([""] if lines and made else []), *made[:1], *(["|" + " --- |" * width] if made else []), *made[1:]])


def _sheets(sheets: list[tuple[str, list[list[str]]]]) -> str:
    named = len(sheets) > 1
    return "\n\n".join((f"{project_documents.SHEET_HEAD}{name}\n\n" if named else "") + table(rows) for name, rows in sheets)


def _word(data: bytes) -> str:
    with ooxml.parts(data) as archive:
        try:
            body = ElementTree.fromstring(ooxml.part(archive, "word/document.xml")).find(_W + "body")
        except ElementTree.ParseError:
            raise Unreadable("Nội dung tệp Word không hợp lệ.") from None
    blocks: list[str] = []

    def visit(node) -> None:
        for child in node:
            if child.tag == _W + "p":
                blocks.append(_words(child).strip())
            elif child.tag == _W + "tbl":
                blocks.append(table([[_words(cell) for cell in row.iter(_W + "tc")] for row in child.iter(_W + "tr")]))
            elif child.tag in (_W + "sdt", _W + "sdtContent"):  # a content control holds paragraphs of its own
                visit(child)

    visit(body if body is not None else ())
    return "\n\n".join(block for block in blocks if block)


def _words(node) -> str:
    if node.tag == _W + "t":
        return node.text or ""
    if node.tag in (_W + "tab", _W + "br", _W + "cr"):
        return " "
    if node.tag.endswith("}Fallback"):  # the same text box again, for an older Word
        return ""
    return "".join(map(_words, node)) + (" " if node.tag == _W + "p" else "")
