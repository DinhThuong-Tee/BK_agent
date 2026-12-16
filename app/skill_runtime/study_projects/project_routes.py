"""Study project API routes."""
from __future__ import annotations

import logging
import unicodedata
from urllib.parse import unquote
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

from app.db.repositories.project_store import (
    FIELDS, _project, add_document, connection, delete_project, documents, require_project,
)
from app.skill_runtime.study_projects.project_documents import MAX_UPLOAD_BYTES, extract_document
from app.core.http_guard import require_local_json, require_loopback_origin

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/projects", tags=["projects"])


class _NoNul(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def _no_nul(cls, value):
        # PostgreSQL text cannot hold NUL; a pasted one made the save fail with 500 (review F133).
        return value.replace("\x00", "") if isinstance(value, str) else value


class ProjectInput(_NoNul):
    name: str = Field(min_length=1, max_length=120)
    subject: str = Field(default="", max_length=120)
    level: str = Field(default="", max_length=120)
    student_goal: str = Field(default="", max_length=1000)
    deadlines: str = Field(default="", max_length=1000)
    custom_instructions: str = Field(default="", max_length=4000)
    student_notes: str = Field(default="", max_length=4000)


class ProjectPatch(_NoNul):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    subject: str | None = Field(default=None, max_length=120)
    level: str | None = Field(default=None, max_length=120)
    student_goal: str | None = Field(default=None, max_length=1000)
    deadlines: str | None = Field(default=None, max_length=1000)
    custom_instructions: str | None = Field(default=None, max_length=4000)
    student_notes: str | None = Field(default=None, max_length=4000)


def _same_name(left: str, right: str) -> bool:
    """Names compare without case (Vietnamese letters too: SQL lower() folds ASCII only)."""
    fold = lambda value: unicodedata.normalize("NFC", " ".join(value.split())).casefold()
    return fold(left) == fold(right)


def _refuse_taken_name(conn, name: str, project_id: str | None = None) -> None:
    """Two projects with one name could not be told apart in the list or the chat (T-PRJ-03)."""
    for other_id, other_name in conn.execute("SELECT id, name FROM study_projects").fetchall():
        if other_id != project_id and _same_name(other_name, name):
            raise HTTPException(409, f"Đã có dự án tên “{other_name}”. Hãy chọn tên khác.")


@router.get("")
def list_projects(request: Request):
    require_loopback_origin(request)
    with connection() as (conn, _):
        rows = conn.execute(f"SELECT id, {', '.join(FIELDS)}, (SELECT COUNT(*) FROM study_documents d "
                            "WHERE d.project_id = study_projects.id) FROM study_projects ORDER BY updated_at DESC").fetchall()
    return {"projects": [{**_project(row[:-1]), "document_count": int(row[-1])} for row in rows]}


@router.post("", status_code=201)
def create_project(payload: ProjectInput, request: Request):
    require_local_json(request)
    if not payload.name.strip():
        raise HTTPException(422, "Tên dự án không được để trống.")
    project_id = str(uuid4())
    values = [getattr(payload, field) for field in FIELDS]
    values[0] = values[0].strip()
    with connection() as (conn, p):
        _refuse_taken_name(conn, values[0])
        conn.execute(f"INSERT INTO study_projects(id, {', '.join(FIELDS)}) VALUES ({', '.join([p] * 8)})", (project_id, *values))
    return require_project(project_id)


@router.get("/{project_id}")
def read_project(project_id: str, request: Request):
    require_loopback_origin(request)
    return require_project(project_id)


@router.patch("/{project_id}")
def update_project(project_id: str, payload: ProjectPatch, request: Request):
    require_local_json(request)
    require_project(project_id)
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    if "name" in changes:
        changes["name"] = changes["name"].strip()
        if not changes["name"]:
            raise HTTPException(422, "Tên dự án không được để trống.")
    if changes:
        with connection() as (conn, p):
            if "name" in changes:
                _refuse_taken_name(conn, changes["name"], project_id)
            assignments = ", ".join(f"{field}={p}" for field in changes)
            timestamp = "now()" if p == "%s" else "CURRENT_TIMESTAMP"
            conn.execute(f"UPDATE study_projects SET {assignments}, updated_at={timestamp} WHERE id={p}", (*changes.values(), project_id))
    return require_project(project_id)


@router.get("/{project_id}/documents")
def list_documents(project_id: str, request: Request):
    require_loopback_origin(request)
    require_project(project_id)
    return {"documents": documents(project_id)}


@router.post("/{project_id}/documents", status_code=201)
async def upload_document(project_id: str, request: Request):
    require_loopback_origin(request)
    # Database calls go to a worker thread, as in document_reader/attachments.py: a slow PostgreSQL (5 s connect
    # timeout) must not stall the event loop that serves every other request (skills review 2026-12-08).
    await run_in_threadpool(require_project, project_id)
    filename = unquote(request.headers.get("x-filename", "")).strip()
    filename = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    if not filename or len(filename) > 180:
        raise HTTPException(422, "Tên tài liệu không hợp lệ.")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Tài liệu tối đa 20 MB.")
    content = await run_in_threadpool(extract_document, filename, bytes(data))
    return await run_in_threadpool(add_document, project_id, filename, content)


@router.delete("/{project_id}/documents/{document_id}")
def delete_document(project_id: str, document_id: str, request: Request):
    require_loopback_origin(request)
    require_project(project_id)
    with connection() as (conn, p):
        result = conn.execute(f"DELETE FROM study_documents WHERE id={p} AND project_id={p}", (document_id, project_id))
        if result.rowcount == 0:
            raise HTTPException(404, "Không tìm thấy tài liệu trong dự án.")
    return {"deleted": True}


class DeleteProject(BaseModel):
    """The project's name typed again: the confirmation that this exact project goes."""
    name: str = Field(min_length=1, max_length=120)


@router.post("/{project_id}/delete")
def remove_project(project_id: str, payload: DeleteProject, request: Request):
    require_local_json(request)
    project = require_project(project_id)
    if payload.name.strip() != project["name"].strip():
        raise HTTPException(409, "Tên nhập lại không khớp tên dự án; dự án chưa bị xóa.")
    counts = delete_project(project_id)
    try:  # the project's own notes in the agent's memory go with it (docs/memory.md)
        from app.core.memory import store as memory_store
        memory_store.delete_project_memory(project_id)
    except Exception:  # noqa: BLE001 - the project is deleted; leftover notes are read by no chat
        logger.warning("project_memory_delete_failed", exc_info=True)
    return {"deleted": True, **counts}
