"""One face for every kind of file: what kind it is, its text as the model reads it, and the same file with some of that text
changed. ``text`` and ``edited`` go by the same lines, so what the model copies from the one is found by the other."""
from __future__ import annotations

import codecs
import os
import re

from app.core.documents import new_word, office, pdf, sheets, word_slides
from app.core.documents.ooxml import OLD_OFFICE, Unreadable
from mcp_servers.services.computer_files import reading

WORD, SLIDES, SHEETS, PDF, TEXT = "word", "slides", "sheets", "pdf", "text"
KINDS = {".docx": WORD, ".pptx": SLIDES, ".xlsx": SHEETS, ".pdf": PDF}
OLD = tuple(office.MODERN)
TEXT_KINDS = {".txt", ".md", ".csv", ".tsv", ".tex", ".bib", ".json", ".yaml", ".yml", ".xml", ".html", ".htm", ".css", ".ini", ".toml", ".log", ".srt",
              ".py", ".ipynb", ".java", ".c", ".h", ".cpp", ".hpp", ".cs", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".rb", ".php", ".kt", ".swift",
              ".sql", ".r", ".m", ".sty", ".cls", ".v", ".vhd", ".asm", ".s", ".sh", ".ps1", ".bat", ".cmd", ".gitignore", ".cfg", ".conf", ""}
OLD_ENCODING = ("Tệp không ghi bằng UTF-8 nên app không sửa, để khỏi làm hỏng dấu tiếng Việt. Sinh viên có thể mở bằng Notepad và "
                "lưu lại với mã hóa UTF-8.")
CANNOT = "App chưa sửa được loại tệp {kind}; app sửa được Word, PowerPoint, Excel, PDF và tệp chữ."
_MARKS = {"utf-8-sig": codecs.BOM_UTF8, "utf-16-le": codecs.BOM_UTF16_LE, "utf-16-be": codecs.BOM_UTF16_BE}


def suffix(name: str) -> str:
    return os.path.splitext(name.lower())[1]


def kind(name: str, data: bytes) -> str:
    """word | slides | sheets | pdf | text; Unreadable for a file the app cannot change."""
    ending = suffix(name)
    if ending in KINDS:
        if ending != ".pdf" and data.startswith(OLD_OFFICE):
            raise Unreadable("Tệp có mật khẩu nên app không mở được. Sinh viên bỏ mật khẩu trong Office rồi thử lại.")
        return KINDS[ending]
    if ending in TEXT_KINDS:
        return TEXT
    raise Unreadable(CANNOT.format(kind=ending or "này"))


def text(name: str, data: bytes) -> str:
    found = kind(name, data)
    if found == TEXT:
        return _decoded(data)[0]
    if found == PDF:
        return pdf.text(data)
    return sheets.text(data) if found == SHEETS else word_slides.text(data, slides=found == SLIDES)


def _decoded(data: bytes) -> tuple[str, str]:
    try:
        return reading.decode(data)
    except (ValueError, UnicodeDecodeError):
        raise Unreadable("Tệp này không phải tệp chữ.") from None


def edited(name: str, data: bytes, edits: list[dict] | None, cells: list[dict] | None) -> bytes:
    """The file with the edits [{old, new, every}] made, or of an Excel file the cells [{sheet, cell, value}] set."""
    found = kind(name, data)
    if found == SHEETS:
        if not cells or edits:
            raise Unreadable("Sửa tệp Excel bằng cells: tên bảng, tên ô và giá trị mới, không dùng edits.")
        return sheets.edited(data, cells)
    if not edits or cells:
        raise Unreadable("Sửa tệp này bằng edits (old, new), không dùng cells.")
    if found == PDF:
        return pdf.edited(data, edits)
    if found == TEXT:
        return _text_edited(data, edits)
    return word_slides.edited(data, found == SLIDES, edits)


def _text_edited(data: bytes, edits: list[dict]) -> bytes:
    whole, encoding = _decoded(data)
    if not encoding:
        raise Unreadable(OLD_ENCODING)
    line_end = "\r\n" if whole.count("\r\n") * 2 > whole.count("\n") else "\n"
    for number, edit in enumerate(edits, 1):
        old, new = (edit[key].replace("\r\n", "\n") for key in ("old", "new"))
        found = [match.span() for match in re.finditer("\r?\n".join(map(re.escape, old.split("\n"))), whole)]
        for start, end in reversed(word_slides.only(found, bool(edit.get("every")), number)):
            whole = whole[:start] + new.replace("\n", line_end) + whole[end:]
    try:
        return _MARKS.get(encoding, b"") + whole.encode(encoding.removesuffix("-sig"))
    except UnicodeEncodeError:
        raise Unreadable("Nội dung mới có ký tự không ghi được.") from None


def made(name: str, content: str) -> bytes:
    """A new file: Word from Markdown, or a text file as written."""
    ending = suffix(name)
    if ending == ".docx":
        return new_word.made(content)
    if ending not in TEXT_KINDS or not ending:
        raise Unreadable("App tạo mới được tệp Word (.docx) và tệp chữ (.txt, .md, .csv…). Với PDF, PowerPoint hay Excel thì app chỉ sửa tệp có sẵn.")
    whole = content.replace("\r\n", "\n")
    if ending in (".bat", ".cmd"):
        whole = whole.replace("\n", "\r\n")
    return (codecs.BOM_UTF8 if ending == ".csv" else b"") + whole.encode("utf-8", "replace")  # without it Excel misreads Vietnamese
