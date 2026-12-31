"""Project storage and session/document persistence."""
from __future__ import annotations

from contextlib import contextmanager
from uuid import uuid4

from fastapi import HTTPException

from app import chat_store
from app.core.sqlite_db import open_db
from app.db.repositories.chat_store import CHAT_MIGRATIONS

FIELDS = ("name", "subject", "level", "student_goal", "deadlines", "custom_instructions", "student_notes")


@contextmanager
def connection():
    dsn = chat_store.postgres_url()
    if not dsn:
        with open_db(chat_store.DB_PATH, migrations=CHAT_MIGRATIONS, foreign_keys=True) as conn:
            yield conn, "?"
        return
    import psycopg
    from app.db.repositories.chat_postgres import ensure_schema
    conn = psycopg.connect(dsn, connect_timeout=5)
    try:
        # study_* tables come from migration 0003, applied once per process under the migration lock; this used
        # to run five DDL statements on every call without it (F088, F148).
        ensure_schema(conn, dsn)
        yield conn, "%s"
        conn.commit()
    finally:
        conn.close()


def _legacy_connection():
    # Look connection up at call time so tests can patch this module's connection().
    return connection()


def _project(row):
    if not row:
        return None
    return dict(zip(("id", *FIELDS), row))


def get_project(project_id: str):
    with _legacy_connection() as (conn, p):
        row = conn.execute(f"SELECT id, {', '.join(FIELDS)} FROM study_projects WHERE id={p}", (project_id,)).fetchone()
    return _project(row)


def project_names() -> list[tuple[str, str]]:
    """[(id, name)] of every project, most recently changed first (the «Bộ nhớ» page lists each project's notes)."""
    with _legacy_connection() as (conn, _):
        return [(str(row[0]), str(row[1])) for row in
                conn.execute("SELECT id, name FROM study_projects ORDER BY updated_at DESC").fetchall()]


def require_project(project_id: str):
    project = get_project(project_id)
    if not project:
        raise HTTPException(404, "Không tìm thấy dự án học tập.")
    return project


def project_for_session(session_id: str):
    with _legacy_connection() as (conn, p):
        row = conn.execute(f"SELECT project_id FROM study_sessions WHERE session_id={p}", (session_id,)).fetchone()
    return row[0] if row else None


def bind_session(project_id: str, session_id: str):
    require_project(project_id)
    with _legacy_connection() as (conn, p):
        row = conn.execute(f"SELECT project_id FROM study_sessions WHERE session_id={p}", (session_id,)).fetchone()
        if row and row[0] != project_id:
            raise HTTPException(409, "Cuộc trò chuyện này thuộc dự án khác.")
        if not row:
            if chat_store.transcript(session_id):
                raise HTTPException(409, "Cuộc trò chuyện đã có nội dung ngoài dự án. Hãy tạo cuộc trò chuyện mới.")
            conn.execute(f"INSERT INTO study_sessions(session_id, project_id) VALUES ({p}, {p})", (session_id, project_id))


def forget_session(session_id: str) -> None:
    """Drop one conversation's link to its project (the conversation was deleted); the project and its documents stay."""
    with _legacy_connection() as (conn, p):
        conn.execute(f"DELETE FROM study_sessions WHERE session_id={p}", (session_id,))


def documents(project_id: str, include_content: bool = False):
    with _legacy_connection() as (conn, p):
        cols = "id, filename, content" if include_content else "id, filename"
        ordering = "created_at, id" if p == "%s" else "rowid"
        rows = conn.execute(f"SELECT {cols} FROM study_documents WHERE project_id={p} ORDER BY {ordering}", (project_id,)).fetchall()
    return [dict(zip(("id", "filename", "content") if include_content else ("id", "filename"), row)) for row in rows]


def add_document(project_id: str, filename: str, content: str):
    """Persist extracted text so every later chat turn can retrieve it. A text the project already holds is not stored
    twice (its passages would fill the few a question gets): the document it has is returned, with ``duplicate``."""
    require_project(project_id)
    # A NUL from PDF extraction is refused by PostgreSQL TEXT (SQLite keeps it); it carries no meaning (F133).
    filename, content = filename.replace("\x00", ""), content.replace("\x00", "")
    with _legacy_connection() as (conn, p):
        same = conn.execute(f"SELECT id, filename FROM study_documents WHERE project_id={p} AND content={p}",
                            (project_id, content)).fetchone()
        if same:
            return {"id": same[0], "filename": same[1], "duplicate": True}
        count = conn.execute(f"SELECT COUNT(*) FROM study_documents WHERE project_id={p}", (project_id,)).fetchone()[0]
        if count >= 20:
            raise HTTPException(413, "Mỗi dự án hỗ trợ tối đa 20 tài liệu.")
        doc_id = str(uuid4())
        conn.execute(f"INSERT INTO study_documents(id, project_id, filename, content) VALUES ({', '.join([p] * 4)})", (doc_id, project_id, filename, content))
    return {"id": doc_id, "filename": filename, "duplicate": False}


def delete_project(project_id: str) -> dict[str, int]:
    """Remove a project and its documents (plan item J2). Its conversations are kept: they lose the project link
    (study_sessions rows cascade) and show under Trò chuyện, so nothing the student wrote is lost."""
    with _legacy_connection() as (conn, p):
        documents_count = conn.execute(f"SELECT COUNT(*) FROM study_documents WHERE project_id={p}", (project_id,)).fetchone()[0]
        sessions_count = conn.execute(f"SELECT COUNT(*) FROM study_sessions WHERE project_id={p}", (project_id,)).fetchone()[0]
        conn.execute(f"DELETE FROM study_documents WHERE project_id={p}", (project_id,))
        conn.execute(f"DELETE FROM study_sessions WHERE project_id={p}", (project_id,))
        deleted = conn.execute(f"DELETE FROM study_projects WHERE id={p}", (project_id,)).rowcount
    if not deleted:
        raise HTTPException(404, "Không tìm thấy dự án học tập.")
    return {"documents": documents_count, "conversations": sessions_count}
