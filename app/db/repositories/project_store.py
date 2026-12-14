"""Project storage and session/document persistence."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from uuid import uuid4

from fastapi import HTTPException

from app import chat_store

FIELDS = ("name", "subject", "level", "student_goal", "deadlines", "custom_instructions", "student_notes")


@contextmanager
def connection():
    dsn = chat_store.postgres_url()
    if dsn:
        import psycopg
        from app.db.repositories.chat_postgres import ensure_schema
        conn = psycopg.connect(dsn, connect_timeout=5)
        # study_* tables come from migration 0003, applied once per process under the migration lock; this used
        # to run five DDL statements on every call without it (F088, F148).
        try:
            ensure_schema(conn, dsn)
        except BaseException:
            conn.close()
            raise
        sql = []
        placeholder = "%s"
    else:
        chat_store.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(chat_store.DB_PATH, timeout=15)
        conn.execute("PRAGMA foreign_keys=ON")
        sql = [
            """CREATE TABLE IF NOT EXISTS study_projects (id TEXT PRIMARY KEY, name TEXT NOT NULL,
            subject TEXT NOT NULL, level TEXT NOT NULL, student_goal TEXT NOT NULL, deadlines TEXT NOT NULL,
            custom_instructions TEXT NOT NULL, student_notes TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE IF NOT EXISTS study_documents (id TEXT PRIMARY KEY, project_id TEXT NOT NULL
            REFERENCES study_projects(id) ON DELETE CASCADE, filename TEXT NOT NULL, content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE IF NOT EXISTS study_sessions (session_id TEXT PRIMARY KEY, project_id TEXT NOT NULL
            REFERENCES study_projects(id) ON DELETE CASCADE)""",
            "CREATE INDEX IF NOT EXISTS study_documents_project_idx ON study_documents(project_id)",
            "CREATE INDEX IF NOT EXISTS study_sessions_project_idx ON study_sessions(project_id)",
        ]
        placeholder = "?"
    try:
        for statement in sql:
            conn.execute(statement)
        conn.commit()
        yield conn, placeholder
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


def sessions_for_project(project_id: str | None):
    with _legacy_connection() as (conn, p):
        if project_id:
            rows = conn.execute(f"SELECT session_id FROM study_sessions WHERE project_id={p}", (project_id,)).fetchall()
        else:
            rows = conn.execute("SELECT session_id FROM study_sessions").fetchall()
    return {row[0] for row in rows}


def documents(project_id: str, include_content: bool = False):
    with _legacy_connection() as (conn, p):
        cols = "id, filename, content" if include_content else "id, filename"
        ordering = "created_at, id" if p == "%s" else "rowid"
        rows = conn.execute(f"SELECT {cols} FROM study_documents WHERE project_id={p} ORDER BY {ordering}", (project_id,)).fetchall()
    return [dict(zip(("id", "filename", "content") if include_content else ("id", "filename"), row)) for row in rows]


def add_document(project_id: str, filename: str, content: str):
    """Persist extracted text so every later chat turn can retrieve it."""
    require_project(project_id)
    # A NUL from PDF extraction is refused by PostgreSQL TEXT (SQLite keeps it); it carries no meaning (F133).
    filename, content = filename.replace("\x00", ""), content.replace("\x00", "")
    with _legacy_connection() as (conn, p):
        count = conn.execute(f"SELECT COUNT(*) FROM study_documents WHERE project_id={p}", (project_id,)).fetchone()[0]
        if count >= 20:
            raise HTTPException(413, "Mỗi dự án hỗ trợ tối đa 20 tài liệu.")
        doc_id = str(uuid4())
        conn.execute(f"INSERT INTO study_documents(id, project_id, filename, content) VALUES ({', '.join([p] * 4)})", (doc_id, project_id, filename, content))
    return {"id": doc_id, "filename": filename}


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
