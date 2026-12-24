"""Extract searchable text from local documents (a project's, or one sent in a chat) without executing macros."""
from __future__ import annotations

import csv
import io
import math
import re
import time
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


def sheet_rows(filename: str, data: bytes) -> list[list[str]]:
    """The first sheet of an Excel file (.xlsx, .xls, or a web page a site named .xls), without its empty rows."""
    try:
        if data.startswith(legacy_office.MAGIC):
            if legacy_office.kind_of(data) != "xls":
                raise HTTPException(422, "Tệp này không phải tệp Excel. Hãy kiểm tra lại tên tệp.")
            table = legacy_office.xls_rows(data)
        elif legacy_office.is_page(data):
            table = legacy_office.read_page(data)[1]
        else:
            with ZipFile(BytesIO(data)) as book:
                if sum(item.file_size for item in book.infolist()) > MAX_ZIP_UNCOMPRESSED:
                    raise HTTPException(413, "Tệp Excel quá lớn sau khi giải nén.")
            table = timetable.read_xlsx(data)
    except legacy_office.LegacyError as exc:
        raise HTTPException(422, str(exc)) from None
    except HTTPException:
        raise
    except (*timetable.READ_ERRORS, RuntimeError, NotImplementedError) as exc:  # the last two: a password, an odd zip
        raise HTTPException(422, f"Không đọc được tệp Excel ({timetable.read_error(exc)}). Hãy mở bằng Excel, lưu lại "
                                 "thành .xlsx rồi gửi lại.")
    return [row for row in table if any(row)]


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
        content = legacy_office.from_tcvn3(table_text(sheet_rows(filename, data)))
    elif suffix in {"txt", "md", "csv"}:
        try:
            content = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise HTTPException(422, "Tài liệu văn bản phải dùng mã hóa UTF-8.")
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


STOP_WORDS = {"cua", "cho", "toi", "the", "nao", "nhung", "duoc", "trong", "hay"}
BM25_K1, BM25_B = 1.5, 0.75


def _terms(text: str) -> list[str]:
    normalized = fold(text)  # also đ -> d, so "điều" and "dieu" match
    return [term for term in re.findall(r"[a-z0-9]{2,}", normalized) if term not in STOP_WORDS]


def _tokens(text: str):
    return set(_terms(text))


_chunk_cache: dict[str, tuple[int, str, list[tuple]]] = {}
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
    pages = content.split("\f") if suffix in PAGED else [content]
    chunks = []
    for page_number, page in enumerate(pages, 1):
        for index, offset in enumerate(range(0, len(page), 1400), 1):
            chunk = page[offset:offset + 1600]
            terms = _terms(chunk)
            section = (f"trang {page_number}" if suffix == "pdf" else f"slide {page_number}") if suffix in PAGED else f"đoạn {index}"
            chunks.append((filename, section, chunk, Counter(terms), len(terms)))
    _chunk_cache.pop(doc["id"], None)
    while len(_chunk_cache) >= CHUNK_CACHE_DOCUMENTS:
        _chunk_cache.pop(next(iter(_chunk_cache)))
    _chunk_cache[doc["id"]] = (stamp, filename, chunks)
    return chunks


def relevant_chunks(project_id: str, question: str, limit: int = 5):
    """The project's passages for a question, ranked by BM25 over the project's own chunks (plan item J3).

    The old score was the share of question words present in a chunk: a common word counted as much as the one
    rare term that names the topic, and a chunk saying it ten times scored like one saying it once."""
    query = _tokens(question)
    project_docs = documents(project_id, include_content=True)
    chunks = [chunk for doc in project_docs for chunk in _document_chunks(doc)]  # (filename, section, text, term counts, length)
    ranked = []
    if chunks and query:
        average = sum(item[4] for item in chunks) / len(chunks) or 1
        frequency = {term: sum(1 for item in chunks if term in item[3]) for term in query}
        idf = {term: math.log(1 + (len(chunks) - count + 0.5) / (count + 0.5)) for term, count in frequency.items()}
        for filename, section, chunk, counts, length in chunks:
            score = sum(idf[term] * counts[term] * (BM25_K1 + 1)
                        / (counts[term] + BM25_K1 * (1 - BM25_B + BM25_B * length / average))
                        for term in query if counts[term])
            if score > 0:
                ranked.append((score, filename, section, chunk))
    ranked.sort(key=lambda item: item[0], reverse=True)
    if not ranked and re.search(r"\b(tai lieu|slide|pdf|word|pptx?|docx?|xlsx?|excel|tom tat|bai giang)\b", fold(question)):
        # Generic requests such as "tóm tắt tài liệu vừa tải" have no lexical
        # overlap with the document. Prefer the most recently uploaded file.
        for doc in reversed(project_docs):
            suffix = doc["filename"].rsplit(".", 1)[-1].lower()
            for page_number, page in enumerate(doc["content"].split("\f"), 1):
                for index, offset in enumerate(range(0, len(page), 1600), 1):
                    chunk = page[offset:offset + 1600]
                    if chunk.strip():
                        section = f"trang {page_number}" if suffix == "pdf" else f"slide {page_number}" if suffix in PAGED else f"đoạn {index}"
                        ranked.append((0.01, doc["filename"], section, chunk))
                        if len(ranked) >= limit:
                            return ranked
            if ranked:
                break
    return ranked[:limit]
