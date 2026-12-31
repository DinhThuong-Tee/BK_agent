"""Read a chat attachment (image, text file, Excel sheet, PDF, Word or PowerPoint, the old formats too) into text stored with the session.

Outside a project, the term's timetable of the school (.xlsx, .xls, .csv; thousands of classes) is not cut into that text: the
file itself is kept where the timetable tools read it (timetable.save_upload), and the text only says so. Before
2026-12-24 the student was told to put the file into the app's data folder by hand.
"""
from __future__ import annotations

from urllib.parse import unquote
from uuid import UUID, uuid4

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool

from app import chat_store
from app.core import user_files
from app.core.settings import DOCUMENT_TEXT_LIMIT
from app.db.repositories import project_store
from mcp_servers.services.academic_registration import timetable
from mcp_servers.services.document_reader.ocr import read_image_bytes
from app.skill_runtime.study_projects.project_documents import (DOCUMENTS, MAX_UPLOAD_BYTES, SHEETS, extract_document,
                                                                 numbered_pages, plain_text, table_text, workbook,
                                                                 workbook_text)

# A class table longer than this (what the agent's step model sees of an attachment, agent/runtime.py) is the school's
# timetable of the term; a shorter one is the student's own list, read whole from the text and never kept as the term's.
OWN_TABLE_CHARS = 10_000


def _keep_timetable(filename: str, data: bytes, text: str, table: list[list[str]] | None) -> dict | None:
    """Keep the term's timetable file; {name, term, classes}, or None when the file is not one.
    ``table``: the sheet of an Excel file, whose header cells may hold line breaks. An .xls is kept as a .csv, which the
    timetable tools read."""
    if len(text) <= OWN_TABLE_CHARS or not filename.lower().endswith((*SHEETS, ".csv")):
        return None
    try:
        rows = timetable.parse_text(text) if table is None else timetable.rows_from_table(table)
    except timetable.READ_ERRORS:
        return None
    if not any(row["meetings"] for row in rows):
        return None
    if not filename.lower().endswith(".xlsx"):  # an .xls, or a .csv in whatever encoding it came
        filename, data = filename[:-4] + ".csv", text.encode("utf-8-sig")
    try:
        path = timetable.save_upload(filename, data, rows)
    except OSError:
        raise HTTPException(503, "Chưa lưu được file thời khóa biểu trên máy (file cũ có thể đang mở trong Excel). Hãy đóng "
                                 "Excel rồi gửi lại.")
    return {"name": path.name, "term": timetable.file_term(path), "classes": len(rows)}


def _timetable_text(kept: dict) -> str:
    return (f"File thời khóa biểu của Trường: {kept['name']}, kỳ {kept['term'] or 'không ghi trong file'}, "
            f"{kept['classes']} lớp. App đã đọc cả file và giữ trên máy. Bảng lớp không chép ở đây; tra theo mã lớp "
            "hoặc mã học phần bằng tool tra thời khóa biểu (read_timetable).")


async def read_attachment(request: Request, session_id: UUID, project_id: UUID | None) -> dict:
    """Validate, read and store one upload; the caller has already checked the request origin."""
    filename = unquote(request.headers.get("x-filename", "")).strip().rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    name = filename.lower()
    document_file = bool(project_id and name.endswith((*DOCUMENTS, *SHEETS, ".txt", ".md", ".csv")))
    chat_document = not project_id and name.endswith(DOCUMENTS)
    # Database calls go to a worker thread: a slow PostgreSQL (5 s connect timeout) must not stall the event
    # loop, and with it every other request (F037).
    if project_id:
        await run_in_threadpool(project_store.bind_session, str(project_id), str(session_id))
        if filename and (not name.endswith((".png", ".jpg", ".jpeg")) and not document_file):
            raise HTTPException(415, "Trong dự án, hỗ trợ PDF, Word, PowerPoint, Excel, TXT, MD, CSV và ảnh PNG/JPG.")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > (MAX_UPLOAD_BYTES if document_file or chat_document else 8 * 1024 * 1024):
            raise HTTPException(413, "Tài liệu tối đa 20 MB; ảnh tối đa 8 MB." if project_id or chat_document else "Tệp tối đa 8 MB.")
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    saved_document = kept = None
    truncated = False
    if document_file:
        if len(filename) > 180:
            raise HTTPException(422, "Tên tài liệu không hợp lệ.")
        text = await run_in_threadpool(extract_document, filename, bytes(data))
        saved_document = await run_in_threadpool(project_store.add_document, str(project_id), filename, text)
    elif chat_document:
        text = numbered_pages(filename, await run_in_threadpool(extract_document, filename, bytes(data), DOCUMENT_TEXT_LIMIT))
        truncated = len(text) > DOCUMENT_TEXT_LIMIT
        text = text[:DOCUMENT_TEXT_LIMIT]
    elif name.endswith(SHEETS) or media_type in {"text/plain", "text/csv", "text/markdown"}:
        sheets = await run_in_threadpool(workbook, filename, bytes(data)) if name.endswith(SHEETS) else None
        table = None if sheets is None else next((rows for _, rows in sheets), [])  # the term's timetable: the first sheet
        text = plain_text(bytes(data)) if table is None else table_text(table)
        if "\x00" in text:
            raise HTTPException(422, "Tệp văn bản chứa dữ liệu không hợp lệ.")
        kept = await run_in_threadpool(_keep_timetable, filename, bytes(data), text, table)
        if kept:
            text = _timetable_text(kept)
        elif sheets:
            text = workbook_text(sheets, "\n")
        # A longer file is cut, not refused: every reader of an attachment already reads at most this much.
        truncated = len(text) > DOCUMENT_TEXT_LIMIT
        text = text[:DOCUMENT_TEXT_LIMIT]
    elif media_type in {"image/png", "image/jpeg", "application/octet-stream", ""}:
        # The page sends X-Allow-Remote-OCR: 1 only after the student agreed to a 428 question (mcp_servers/services/document_reader/ocr.py, plan R6).
        consent = {"allow_remote": True} if request.headers.get("x-allow-remote-ocr") == "1" else {}
        text = await run_in_threadpool(read_image_bytes, bytes(data), **consent)
    else:
        raise HTTPException(415, "Hỗ trợ ảnh PNG/JPG, PDF, Word, PowerPoint, Excel và TXT/CSV/MD (UTF-8).")
    if not text.strip():
        raise HTTPException(422, "Chưa đọc được nội dung ảnh/tệp. Hãy gửi ảnh rõ hơn hoặc nhập văn bản.")
    attachment = str(uuid4())
    # Stored as plain text in the chat database (SQLite or PostgreSQL), like the chat history (F065,
    # docs/postgresql_chat.md); it expires after an hour.
    await run_in_threadpool(chat_store.put_attachment, str(session_id), attachment, text)
    if not project_id and user_files.suffix(name) in user_files.TYPES:  # for a script the student allows on its card
        user_files.keep(str(session_id), attachment, await run_in_threadpool(user_files.checked, filename, bytes(data)))
    return {"attachment_id": attachment, "text": text if not saved_document else text[:1000],
            "saved_to_project": bool(saved_document), "document_id": saved_document["id"] if saved_document else None,
            "timetable": kept, "truncated": truncated, "limit": DOCUMENT_TEXT_LIMIT}
