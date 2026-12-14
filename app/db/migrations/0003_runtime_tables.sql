-- The tables the app actually reads and writes on PostgreSQL (F008, F148). They used to be created by inline
-- DDL in app/db/repositories/chat_postgres.py and project_store.py, outside the migration lock, so the
-- schema had two sources. 0001/0002 describe a planned schema no runtime code uses yet.
-- Every statement is IF NOT EXISTS: databases that already have these tables are unchanged.

CREATE TABLE IF NOT EXISTS chat_sessions (id TEXT PRIMARY KEY, state TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS chat_receipts (
    session TEXT NOT NULL,
    request TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    response TEXT,
    PRIMARY KEY(session, request)
);

CREATE TABLE IF NOT EXISTS chat_attachments (
    id TEXT PRIMARY KEY,
    session TEXT NOT NULL,
    text TEXT NOT NULL,
    expires DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS chat_hust_attempts (
    portal TEXT NOT NULL,
    semester TEXT NOT NULL,
    code TEXT NOT NULL,
    status TEXT NOT NULL,
    PRIMARY KEY(portal, semester, code)
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    session TEXT NOT NULL,
    request TEXT NOT NULL,
    role TEXT NOT NULL,
    text TEXT NOT NULL,
    payload TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(session, request, role)
);

CREATE TABLE IF NOT EXISTS study_projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    subject TEXT NOT NULL,
    level TEXT NOT NULL,
    student_goal TEXT NOT NULL,
    deadlines TEXT NOT NULL,
    custom_instructions TEXT NOT NULL,
    student_notes TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS study_documents (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES study_projects(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS study_sessions (
    session_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES study_projects(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS study_documents_project_idx ON study_documents(project_id);
CREATE INDEX IF NOT EXISTS study_sessions_project_idx ON study_sessions(project_id);
