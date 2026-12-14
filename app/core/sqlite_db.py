"""Opening one of the app's local SQLite files: create its folder and tables, commit on success, always close.

The schema statements are ``CREATE … IF NOT EXISTS`` and run on every open, as before: they are cheap, and a
deleted file (tests, a user clearing data/) gets its tables back. PostgreSQL (CHAT_DATABASE_URL) is handled by
the repositories themselves, above this helper.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def open_db(path: Path, *, ddl: str = "", timeout: float = 15, row_factory=None, foreign_keys: bool = False):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=timeout)
    if row_factory is not None:
        conn.row_factory = row_factory
    try:
        if foreign_keys:
            conn.execute("PRAGMA foreign_keys=ON")
        if ddl:
            conn.executescript(ddl)
        yield conn
        conn.commit()
    finally:
        conn.close()
