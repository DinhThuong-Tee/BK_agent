"""Extract searchable text from local documents (a project's, or one sent in a chat) without executing macros."""
from __future__ import annotations

import codecs
import csv
import io
import math
import re
import time
import unicodedata
from collections import Counter
from io import BytesIO
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException

from app.core.routing_text import fold
from app.db.repositories.project_store import documents
from app.skill_runtime.study_projects import legacy_office
from mcp_servers.services.academic_registration import timetable

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_EXTRACTED_CHARS = 300_000
MAX_ZIP_MEMBERS = 3_000
MAX_ZIP_UNCOMPRESSED = 200 * 1024 * 1024
MAX_XML_PART_BYTES = 8 * 1024 * 1024
PDF_MAX_PAGES = 150
PDF_SECONDS = 60.0  # reading a PDF stops here; the pages read so far are kept
SHEETS = (".xlsx", ".xls")
SHEET_HEAD = "Trang tính: "  # opens the text of a sheet, when a workbook has several
PAGED = {"pdf", "pptx", "ppt"}  # a form feed between pages or slides
DOCUMENTS = (".pdf", ".docx", ".doc", ".pptx", ".ppt")  # read by extract_document in a plain chat too
ENCRYPTED_PDF = "PDF có mật khẩu hoặc bị mã hóa. Hãy bỏ mật khẩu rồi tải lên lại."

WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
DRAWING_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
SLIDE_PATTERN = re.compile(r"ppt/slides/slide([1-9][0-9]*)\.xml\Z")


def _office_parts(data: bytes, kind: str) -> list[tuple[str, bytes]]:
    try:
        with ZipFile(BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > MAX_ZIP_MEMBERS or sum(item.file_size for item in members) > MAX_ZIP_UNCOMPRESSED:
                raise HTTPException(413, "Tệp Office quá lớn sau khi giải nén.")
            names = {item.filename for item in members}
            if "[Content_Types].xml" not in names:
                raise HTTPException(422, "Tệp Word/PowerPoint không hợp lệ.")
            if kind == "docx":
                paths = ["word/document.xml"]
                if paths[0] not in names:
                    raise HTTPException(422, "Không tìm thấy nội dung trong tệp Word.")
            else:
                paths = sorted((name for name in names if SLIDE_PATTERN.fullmatch(name)),
                               key=lambda name: int(SLIDE_PATTERN.fullmatch(name).group(1)))
                if not paths or len(paths) > 150:
                    raise HTTPException(422, "PowerPoint phải có từ 1 đến 150 slide.")
            parts = []
            for path in paths:
                info = archive.getinfo(path)
                if info.file_size > MAX_XML_PART_BYTES:
                    raise HTTPException(413, "Nội dung một trang/slide quá lớn.")
                parts.append((path, archive.read(info)))
            return parts
    except HTTPException:
        raise
    except (BadZipFile, KeyError, RuntimeError, OSError):
        raise HTTPException(422, "Không đọc được tệp Word/PowerPoint. Hãy thử lưu lại thành DOCX/PPTX.")


def _office_text(data: bytes, kind: str) -> str:
    pages = []
    for _, xml_data in _office_parts(data, kind):
        try:
            root = ElementTree.fromstring(xml_data)
        except ElementTree.ParseError:
            raise HTTPException(422, "Nội dung Word/PowerPoint không hợp lệ.")
        if kind == "docx":
            paragraphs = root.iter(WORD_NS + "p")
            lines = ["".join(node.text or "" for node in paragraph.iter(WORD_NS + "t")) for paragraph in paragraphs]
        else:
            paragraphs = root.iter(DRAWING_NS + "p")
            lines = ["".join(node.text or "" for node in paragraph.iter(DRAWING_NS + "t")) for paragraph in paragraphs]
        pages.append("\n".join(line for line in lines if line.strip()))
    return "\f".join(pages) if kind == "pptx" else "\n".join(pages)


def _pdf_encrypted(data: bytes) -> bool:
    """A password-protected PDF names an /Encrypt dictionary in its trailer (near the end, or the start when
    linearized)."""
    return b"/Encrypt" in data[-4096:] or b"/Encrypt" in data[:4096]


def _pdf_text(data: bytes, enough: int | None = None) -> str:
    """The text of each page, joined by form feeds. Pages are counted before any is read, and reading stops after
    PDF_SECONDS: a malformed or very heavy PDF used to hold a worker thread for minutes (skills review 2026-12-08).
    What was read in time is kept, with a note that the rest was not. ``enough``: a chat reads only the first characters,
    so a long book is read up to there instead of refused."""
    if _pdf_encrypted(data):
        raise HTTPException(422, ENCRYPTED_PDF)
    try:
        import pdfplumber
        with pdfplumber.open(BytesIO(data)) as pdf:
            total = len(pdf.pages)
            if total > PDF_MAX_PAGES and enough is None:
                raise HTTPException(413, f"PDF tối đa {PDF_MAX_PAGES} trang.")
            started, pages = time.monotonic(), []
            for page in pdf.pages:
                if time.monotonic() - started > PDF_SECONDS:
                    if not any(text.strip() for text in pages):
                        raise HTTPException(422, "PDF này đọc quá lâu. Hãy lưu lại thành PDF hoặc tách nhỏ rồi tải lên.")
                    pages.append(f"[Chỉ đọc được {len(pages)}/{total} trang trong thời gian cho phép; "
                                 "các trang sau chưa được đọc.]")
                    break
                pages.append(page.extract_text() or "")
                if enough is not None and sum(map(len, pages)) > enough:
                    break
            return "\f".join(pages)
    except HTTPException:
        raise
    except Exception as exc:
        if "encrypt" in type(exc).__name__.lower() or "password" in str(exc).lower():
            raise HTTPException(422, ENCRYPTED_PDF)
        raise HTTPException(422, "Không đọc được PDF này; tệp có thể bị hỏng. Hãy lưu lại thành PDF rồi thử lại.")


def workbook(filename: str, data: bytes) -> list[tuple[str, list[list[str]]]]:
    """(name, rows without the empty ones) of each sheet of an Excel file (.xlsx, .xls, or a web page a site named .xls),
    without the empty sheets."""
    try:
        if data.startswith(legacy_office.MAGIC):
            if legacy_office.kind_of(data) != "xls":
                raise HTTPException(422, "Tệp này không phải tệp Excel. Hãy kiểm tra lại tên tệp.")
            sheets = legacy_office.xls_sheets(data)
        elif legacy_office.is_page(data):
            sheets = [("", legacy_office.read_page(data)[1])]
        else:
            with ZipFile(BytesIO(data)) as book:
                if sum(item.file_size for item in book.infolist()) > MAX_ZIP_UNCOMPRESSED:
                    raise HTTPException(413, "Tệp Excel quá lớn sau khi giải nén.")
            sheets = timetable.read_sheets(data)
    except legacy_office.LegacyError as exc:
        raise HTTPException(422, str(exc)) from None
    except HTTPException:
        raise
    except (*timetable.READ_ERRORS, RuntimeError, NotImplementedError) as exc:  # the last two: a password, an odd zip
        raise HTTPException(422, f"Không đọc được tệp Excel ({timetable.read_error(exc)}). Hãy mở bằng Excel, lưu lại "
                                 "thành .xlsx rồi gửi lại.")
    filled = [(" ".join(name.split()), [row for row in rows if any(row)]) for name, rows in sheets]
    return [(name, rows) for name, rows in filled if rows]


def sheet_rows(filename: str, data: bytes) -> list[list[str]]:
    """The rows of the first sheet that has any."""
    return next((rows for _, rows in workbook(filename, data)), [])


def workbook_text(sheets: list[tuple[str, list[list[str]]]], between: str = "\f") -> str:
    """The CSV text of every sheet, each under its name when there are several. A sheet that would take the text over
    MAX_EXTRACTED_CHARS is left out and named at the end, instead of the whole file being refused."""
    if len(sheets) < 2:
        return "".join(table_text(rows) for _, rows in sheets)
    parts, left_out = [], []
    for name, rows in sheets:
        part = f"{SHEET_HEAD}{name}\n{table_text(rows)}"
        if parts and sum(map(len, parts)) + len(part) > MAX_EXTRACTED_CHARS - 2_000:
            left_out.append(name)
        else:
            parts.append(part)
    if left_out:
        parts.append(f"[Tệp quá dài nên chưa đọc các trang tính: {', '.join(left_out)}]"[:1_900])
    return between.join(parts)


def table_text(table: list[list[str]]) -> str:
    """CSV text, one line per row: a cell's own line breaks and tabs become spaces."""
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows([" ".join(value.split()) for value in row] for row in table)
    return out.getvalue()


def _word_or_slides(data: bytes, suffix: str) -> str:
    """Word or PowerPoint, by what the file holds: a .doc may be a .docx, a web page or the old format."""
    if data.startswith(legacy_office.MAGIC):
        try:
            kind = legacy_office.kind_of(data)
            if kind == "doc":
                return legacy_office.doc_text(data)
            if kind == "ppt":
                return "\f".join(legacy_office.ppt_slides(data))
        except legacy_office.LegacyError as exc:
            raise HTTPException(422, str(exc)) from None
        raise HTTPException(422, "Tệp Word/PowerPoint không hợp lệ.")
    if data.startswith(b"{\\rtf"):
        raise HTTPException(422, "Tệp này là RTF. Hãy mở bằng Word, lưu lại thành .docx rồi gửi lại.")
    if legacy_office.is_page(data):
        return legacy_office.read_page(data)[0]
    return _office_text(data, "docx" if suffix.startswith("doc") else "pptx")


def plain_text(data: bytes) -> str:
    """A text file as Windows programs save it: UTF-8, «Unicode» (UTF-16) with its mark, or «ANSI», which is code page
    1258 or an old TCVN3 font for Vietnamese."""
    try:
        if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            return data.decode("utf-16")
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    # A text has no control bytes, a renamed picture or program does; and most of its letters and spaces are ASCII.
    if not re.search(rb"[\x00-\x08\x0e-\x1f\x7f]", data) and 2 * sum(byte < 128 for byte in data) > len(data):
        try:
            old_font = data.decode("latin-1")
            converted = legacy_office.from_tcvn3(old_font)
            return converted if converted != old_font.replace("\xad", "") else unicodedata.normalize("NFC", data.decode("cp1258"))
        except UnicodeDecodeError:
            pass
    raise HTTPException(422, "Không đọc được chữ trong tệp này. Hãy mở tệp bằng Notepad, chọn Lưu thành (Save as), đổi mục "
                             "Mã hóa (Encoding) sang UTF-8 rồi gửi lại.")


def extract_document(filename: str, data: bytes, enough: int | None = None) -> str:
    """The text of a document. ``enough``: the caller keeps only this many characters (a chat attachment), so a longer
    document is not refused."""
    suffix = filename.rsplit(".", 1)[-1].lower()
    if suffix == "pdf":
        if not data.startswith(b"%PDF-"):
            raise HTTPException(422, "Tệp PDF không hợp lệ.")
        content = _pdf_text(data, enough)
    elif suffix in {"docx", "doc", "pptx", "ppt"}:
        content = legacy_office.from_tcvn3(_word_or_slides(data, suffix))
    elif suffix in {"xlsx", "xls"}:
        content = legacy_office.from_tcvn3(workbook_text(workbook(filename, data)))
    elif suffix in {"txt", "md", "csv"}:
        content = plain_text(data)
    else:
        raise HTTPException(415, "Hỗ trợ PDF, Word (DOCX, DOC), PowerPoint (PPTX, PPT), Excel (XLSX, XLS), TXT, MD, CSV.")
    if not content.strip() or "\x00" in content:
        raise HTTPException(422, "Tài liệu rỗng hoặc không trích xuất được chữ. Với bản scan, hãy OCR trước hoặc gửi ảnh chụp từng trang.")
    if len(content) > MAX_EXTRACTED_CHARS and enough is None:
        raise HTTPException(413, "Nội dung trích xuất tối đa 300.000 ký tự.")
    return content


def numbered_pages(filename: str, content: str) -> str:
    """The text with its page or slide numbers, for a question about one of them; other documents unchanged."""
    suffix = filename.rsplit(".", 1)[-1].lower()
    if suffix not in PAGED:
        return content
    name = "Trang" if suffix == "pdf" else "Slide"
    return "\n\n".join(f"[{name} {number}]\n{page.strip()}" for number, page in enumerate(content.split("\f"), 1) if page.strip())


# What a question is made of, whatever it asks: «IT3080 có mấy tín chỉ theo tài liệu?» is about IT3080 and tín chỉ, yet
# "có", "theo", "mấy" picked other files (2026-12-31). With their accents, because without them many are a topic
# ("mấy" / "máy"); FOLDED_QUESTION_WORDS is for a question typed without any.
QUESTION_WORDS = frozenset("có là và về gì bao nhiêu mấy theo ở này đó kia như để khi thì mà với bị đã đang sẽ từ đến ra vào các "
                           "những một ai nào được của cho trong hay hãy tôi mình em bạn thế sao đâu rồi nhé ạ giúp vậy cũng".split())
FOLDED_QUESTION_WORDS = frozenset("la gi nhieu theo nhu voi cac nhung mot nao ve va co".split())
OTHER_ACCENTS = 0.3  # what the same letters with other accents count for ("phần" / "phân")
PASSAGES = 8
STOP_WORDS = {"cua", "cho", "toi", "the", "nao", "nhung", "duoc", "trong", "hay"}
BM25_K1, BM25_B = 1.5, 0.75
# "Tóm tắt tài liệu vừa tải", "nêu các ý chính của slide mới nhất": about a document as a whole. Without REQUEST_PHRASES
# and REQUEST_WORDS nothing is left of such a question; a word that is left is a topic, and the passages are ranked for
# it. Phrases, because one word alone may be a topic ("tài liệu về tài chính").
ABOUT_DOCUMENT = re.compile(r"\b(tai lieu|slide|pdf|word|pptx?|docx?|xlsx?|excel|tom tat|bai giang)\b")
SEVERAL_DOCUMENTS = re.compile(r"\b(?:tat ca|cac|nhung)\s+(?:tai lieu|tep|file|slide|bai giang)\b|\btom tat (?:tat ca|du an)\b")
REQUEST_PHRASES = re.compile(
    r"\b(?:tom tat|tai lieu|bai giang|(?:vua|moi) (?:tai|gui|them|dua)(?: len)?|tai len|moi nhat|liet ke|tat ca|toan bo|ngan gon|"
    r"chi tiet|day du|vui long|noi dung chinh|noi dung|(?:cac |nhung )?(?:y|diem|phan) (?:chinh|quan trong)|noi (?:ve )?gi|viet gi|du an)\b")
REQUEST_WORDS = frozenset("tep file slide pdf word ppt pptx doc docx xls xlsx excel neu cac nhung nay tren ve gi va la "
                          "co mot giup minh em ban nhe voi".split())


def _terms(text: str) -> list[str]:
    normalized = fold(text)  # also đ -> d, so "điều" and "dieu" match
    return [term for term in re.findall(r"[a-z0-9]{2,}", normalized) if term not in STOP_WORDS]


def _tokens(text: str):
    return set(_terms(text))


def _spoken(text: str) -> list[str]:
    """The words with their accents, cut where ``_terms`` cuts them."""
    return re.findall(r"[^\W_]{2,}", unicodedata.normalize("NFC", text).lower())


def _section(suffix: str, page: str, page_number: int, index: int) -> str:
    if suffix in PAGED:
        return f"{'trang' if suffix == 'pdf' else 'slide'} {page_number}"
    if f".{suffix}" in SHEETS and page.startswith(SHEET_HEAD):
        name = page[len(SHEET_HEAD):].split("\n", 1)[0]
        return f"trang tính {name}" + (f", đoạn {index}" if index > 1 else "")
    return f"đoạn {index}"


_chunk_cache: dict[str, tuple[int, str, list[tuple]]] = {}  # chunk: (filename, section, text, term counts, length, words as written)
CHUNK_CACHE_DOCUMENTS = 200


def _document_chunks(doc) -> list[tuple]:
    """A document's tokenized chunks, kept until its text changes: tokenizing every document of a full
    project again at each question cost seconds per turn (review F063)."""
    content, filename = doc["content"], doc["filename"]
    stamp = hash(content)
    cached = _chunk_cache.get(doc["id"])
    if cached and cached[0] == stamp and cached[1] == filename:
        return cached[2]
    suffix = filename.rsplit(".", 1)[-1].lower()
    pages = content.split("\f") if suffix in PAGED or f".{suffix}" in SHEETS else [content]
    chunks = []
    for page_number, page in enumerate(pages, 1):
        for index, offset in enumerate(range(0, len(page), 1400), 1):
            chunk = page[offset:offset + 1600]
            terms = _terms(chunk)
            section = _section(suffix, page, page_number, index)
            # A file is asked for by its name too ("điểm trong bảng điểm"), and so is a sheet.
            called = filename.rsplit(".", 1)[0] + (f" {section}" if section.startswith("trang tính") else "")
            chunks.append((filename, section, chunk, Counter(terms + _terms(called)), len(terms), Counter(_spoken(f"{chunk} {called}"))))
    _chunk_cache.pop(doc["id"], None)
    while len(_chunk_cache) >= CHUNK_CACHE_DOCUMENTS:
        _chunk_cache.pop(next(iter(_chunk_cache)))
    _chunk_cache[doc["id"]] = (stamp, filename, chunks)
    return chunks


def _first_passages(project_docs: list[dict], limit: int, several: bool) -> list[tuple]:
    """The opening passages of the newest document, for a question about a document as a whole; ``several``: of each
    document in turn, the newest first."""
    opened = [[(0.01, *chunk[:3]) for chunk in _document_chunks(doc) if chunk[2].strip()] for doc in reversed(project_docs)]
    opened = [passages for passages in opened if passages]
    if not several:
        return opened[0][:limit] if opened else []
    turns = [passages[index] for index in range(limit) for passages in opened if index < len(passages)]
    return turns[:limit]


def _question_terms(question: str) -> dict[str, set[str]]:
    """{term: the ways the question writes it} without the words any question has; the second is empty when the question
    is typed without accents, and then every way of writing the term counts."""
    query, words = _tokens(question), _spoken(question)
    accented = any(word != fold(word) for word in words)
    common = QUESTION_WORDS if accented else FOLDED_QUESTION_WORDS
    asked: dict[str, set[str]] = {}
    for word in words:
        if word not in common and fold(word) in query:
            asked.setdefault(fold(word), set()).add(word)
    if not asked:  # nothing but such words
        asked = {term: set() for term in query}
    return asked if accented else {term: set() for term in asked}


def _times(term: str, ways: set[str], counts: Counter, spoken: Counter) -> float:
    """How often a passage has the term: written as in the question or without accents, and less for other accents."""
    found = counts[term]
    if not ways or not found:
        return found
    same = min(found, sum(spoken[way] for way in ways | {term}))
    return same + OTHER_ACCENTS * (found - same)


def relevant_chunks(project_id: str, question: str, limit: int | None = None):
    """The project's passages for a question, ranked by BM25 over the project's own chunks (plan item J3).

    A question about a document as a whole ("tóm tắt tài liệu vừa tải") names no topic: it gets the newest document's
    opening passages. Ranked like the others, its everyday words ("các", "chính") picked an older file (2026-12-31).
    About all the documents, it gets the opening of every one, unless the caller sets a ``limit``.

    The old score was the share of question words present in a chunk: a common word counted as much as the one
    rare term that names the topic, and a chunk saying it ten times scored like one saying it once."""
    query = _question_terms(question)
    newest = {}  # one of each text: a file uploaded twice before add_document refused it counts once, as the later one
    for doc in documents(project_id, include_content=True):
        newest.pop(doc["content"], None)
        newest[doc["content"]] = doc
    project_docs = list(newest.values())
    folded = fold(question)
    about_document = ABOUT_DOCUMENT.search(folded) is not None
    if about_document and _tokens(REQUEST_PHRASES.sub(" ", folded)) <= REQUEST_WORDS:
        several = SEVERAL_DOCUMENTS.search(folded) is not None
        return _first_passages(project_docs, limit or max(PASSAGES, len(project_docs) if several else 0), several)
    limit = limit or PASSAGES
    chunks = [chunk for doc in project_docs for chunk in _document_chunks(doc)]
    ranked = []
    if chunks and query:
        average = sum(item[4] for item in chunks) / len(chunks) or 1
        frequency = {term: sum(1 for item in chunks if term in item[3]) for term in query}
        idf = {term: math.log(1 + (len(chunks) - count + 0.5) / (count + 0.5)) for term, count in frequency.items()}
        for filename, section, chunk, counts, length, spoken in chunks:
            times = {term: _times(term, ways, counts, spoken) for term, ways in query.items()}
            score = sum(idf[term] * found * (BM25_K1 + 1) / (found + BM25_K1 * (1 - BM25_B + BM25_B * length / average))
                        for term, found in times.items() if found)
            if score > 0:
                ranked.append((score, filename, section, chunk))
    ranked.sort(key=lambda item: item[0], reverse=True)
    if not ranked and about_document:  # a topic no document has: the newest one, as for a question without a topic
        return _first_passages(project_docs, limit, False)
    return ranked[:limit]
