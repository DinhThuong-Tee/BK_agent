"""«Mã số 2022… có trong danh sách học bổng không?»: the number looked up, letter for letter, in the documents the student
added, and the row it is on.

The app does it, not a model: a student number is masked before any model sees the question (app/core/pii.py), and a
ranked search of a list of thousands of rows does not bring the right one. The result is written above the answer by
the app; the model is only told that it is there. Nothing is kept from one question to the next.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.routing_text import fold
from app.skill_runtime.student_qa.school_updates import extract, store

# 20221234, 202512270, 20260007D; not part of a longer number, an e-mail address or a file name.
_CODE = re.compile(r"(?<![\w@./-])((?:19|20)\d{6,7}[A-Za-z]?)(?![\w@])")
# What the question asks about the number; "MSSV 20221234, em hỏi điều kiện bảo lưu" is not about a list.
_ASKS = re.compile(r"\b(?:danh sach|co ten|co trong|hoc bong|ket qua|trung tuyen|duoc (?:nhan|huong|xet|cap|duyet|mien|giam))\b")
MAX_CODES, MAX_ROWS, ROW_CHARS = 3, 5, 300
NOTE = ("\n(Ghi chú của hệ thống: app đã tự tra mã số sinh viên trong câu hỏi và ghi kết quả ngay phía trên câu trả lời này. "
        "Không nhắc lại, không kết luận người đó có hay không có tên; chỉ nêu ngắn gọn điều các đoạn có nguồn nói thêm về việc được hỏi.)")
FOUND = "**Tra mã số {code}** trong các văn bản bạn đã thêm (chưa đối chiếu): có."
MISSING = ("**Tra mã số {code}**: không thấy trong {count} văn bản bạn đã thêm. Đây chưa phải là kết luận không có tên: danh sách có thể "
           "chưa được thêm vào «Văn bản mới», hoặc app đọc sai chữ. Hãy mở danh sách gốc để kiểm tra.")


@dataclass(frozen=True)
class Report:
    text: str  # Markdown, for the student
    links: list[str]
    found: bool


def codes(question: str) -> list[str]:
    """The student numbers a question asks about, or []."""
    if not _ASKS.search(fold(question)):
        return []
    return list(dict.fromkeys(code.upper() for code in _CODE.findall(question)))[:MAX_CODES]


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[\[\]`*<>]", " ", text).split())


def _rows(code: str) -> list[tuple[dict, str, str, str]]:
    """(document, the file's name or "", its address, the row) of every row with ``code``, the newest document first."""
    wanted = re.compile(rf"(?<!\w){code}{'' if code[-1].isalpha() else '[A-Za-z]?'}(?!\w)", re.IGNORECASE)
    found = []
    for found_id in store.ids():
        written = store.passage_file(found_id).read_text(encoding="utf-8", errors="replace")
        if not wanted.search(written):
            continue
        about, heading = store.meta(found_id), ""
        files = list(zip(about.get("attachments") or [], about.get("files") or []))
        for line in written.splitlines():
            if line.startswith("## "):
                heading = line
            elif match := wanted.search(line):
                name, url = max((file for file in files if extract.file_label(file[0]) in heading), key=lambda file: len(file[0]),
                                default=("", str(about.get("url") or "")))
                start = max(0, match.start() - ROW_CHARS // 2)
                found.append((about, name, url, " · ".join(filter(None, map(str.strip, line[start:start + ROW_CHARS].split("|"))))))
    return sorted(found, key=lambda row: str(row[0].get("date") or ""), reverse=True)


def report(question: str) -> Report | None:
    """What the app says about the numbers of ``question``; None when it asks about none or no document was added."""
    asked, added = codes(question), store.ids()
    if not asked or not added:
        return None
    parts, links, any_found = [], [], False
    for code in asked:
        rows = _rows(code)
        if not rows:
            parts.append(MISSING.format(code=code, count=len(added)))
            continue
        any_found = True
        parts.append(FOUND.format(code=code))
        for about, name, url, row in rows[:MAX_ROWS]:
            url = url.replace("(", "%28").replace(")", "%29").replace(" ", "%20")
            links.append(url)
            day = "/".join(reversed(str(about.get("date") or "").split("-")))
            parts[-1] += (f"\n- [{_plain(name or str(about.get('title') or 'Bản gốc'))}]({url})"
                          + (f", bài «{_plain(str(about.get('title') or ''))}»" if name else "") + (f" ({day})" if day else "") + f": `{_plain(row)}`")
        if len(rows) > MAX_ROWS:
            parts[-1] += f"\n- … và {len(rows) - MAX_ROWS} dòng khác."
    if not any_found:
        about = [store.meta(found_id) for found_id in added]
        unread, old = sum(len(one.get("unread") or []) for one in about), sum(map(store.is_old, about))
        if unread:
            parts.append(f"Còn {unread} tệp đính kèm app chưa đọc được.")
        if old:
            parts.append(f"Còn {old} bài bạn thêm trước đây chưa đọc tệp đính kèm: bấm «Đọc tệp đính kèm» ở Cài đặt → «Văn bản mới».")
    return Report("\n\n".join(parts), links, any_found)
