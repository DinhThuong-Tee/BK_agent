"""Read a chat attachment (image, text file or project document) into text stored with the session."""
from __future__ import annotations

from urllib.parse import unquote
from uuid import UUID, uuid4

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool

from app import chat_store
from app.core.settings import DOCUMENT_TEXT_LIMIT
from app.db.repositories import project_store
from mcp_servers.services.document_reader.ocr import read_image_bytes
from app.skill_runtime.study_projects.project_documents import MAX_UPLOAD_BYTES, extract_document


async def read_attachment(request: Request, session_id: UUID, project_id: UUID | None) -> dict:
    """Validate, read and store one upload; the caller has already checked the request origin."""
    filename = unquote(request.headers.get("x-filename", "")).strip().rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    document_file = bool(project_id and filename.lower().endswith((".pdf", ".docx", ".pptx", ".txt", ".md", ".csv")))
    # Database calls go to a worker thread: a slow PostgreSQL (5 s connect timeout) must not stall the event
    # loop, and with it every other request (F037).
    if project_id:
        await run_in_threadpool(project_store.bind_session, str(project_id), str(session_id))
        if filename and (not filename.lower().endswith((".png", ".jpg", ".jpeg")) and not document_file):
            raise HTTPException(415, "Trong dự án, hỗ trợ PDF, DOCX, PPTX, TXT, MD, CSV và ảnh PNG/JPG.")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > (MAX_UPLOAD_BYTES if document_file else 8 * 1024 * 1024):
            raise HTTPException(413, "Tài liệu tối đa 20 MB; ảnh tối đa 8 MB." if project_id else "Tệp tối đa 8 MB.")
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    saved_document = None
    truncated = False
    if document_file:
        if len(filename) > 180:
            raise HTTPException(422, "Tên tài liệu không hợp lệ.")
        text = await run_in_threadpool(extract_document, filename, bytes(data))
        saved_document = await run_in_threadpool(project_store.add_document, str(project_id), filename, text)
    elif media_type in {"text/plain", "text/csv", "text/markdown"}:
        try:
            text = bytes(data).decode("utf-8-sig")
        except UnicodeDecodeError:
            raise HTTPException(422, "Hãy lưu tệp văn bản bằng mã hóa UTF-8 rồi gửi lại.")
        if "\x00" in text:
            raise HTTPException(422, "Tệp văn bản chứa dữ liệu không hợp lệ.")
        # A longer file is cut, not refused: every reader of an attachment already reads at most this much.
        truncated = len(text) > DOCUMENT_TEXT_LIMIT
        text = text[:DOCUMENT_TEXT_LIMIT]
    elif media_type in {"image/png", "image/jpeg", "application/octet-stream", ""}:
        # The page sends X-Allow-Remote-OCR: 1 only after the student agreed to a 428 question (mcp_servers/services/document_reader/ocr.py, plan R6).
        consent = {"allow_remote": True} if request.headers.get("x-allow-remote-ocr") == "1" else {}
        text = await run_in_threadpool(read_image_bytes, bytes(data), **consent)
    else:
        raise HTTPException(415, "Hỗ trợ ảnh PNG/JPG và tệp TXT/CSV/MD (UTF-8).")
    if not text.strip():
        raise HTTPException(422, "Chưa đọc được nội dung ảnh/tệp. Hãy gửi ảnh rõ hơn hoặc nhập văn bản.")
    attachment = str(uuid4())
    # Stored as plain text in the chat database (SQLite or PostgreSQL), like the chat history (F065,
    # docs/postgresql_chat.md); it expires after an hour.
    await run_in_threadpool(chat_store.put_attachment, str(session_id), attachment, text)
    return {"attachment_id": attachment, "text": text if not saved_document else text[:1000],
            "saved_to_project": bool(saved_document), "document_id": saved_document["id"] if saved_document else None,
            "truncated": truncated, "limit": DOCUMENT_TEXT_LIMIT}
