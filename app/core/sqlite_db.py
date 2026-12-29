"""Opening one of the app's local SQLite files: create its folder, bring its tables up to date, commit on success, always
close. PostgreSQL (CHAT_DATABASE_URL) is handled by the repositories themselves, above this helper.

Each store has a list of numbered migrations, and ``schema_version`` in the file says which have run (docs/db_schema.md).
They run at the first open of a file in a process, and again when the file was deleted (tests, a user clearing data/).
Migration 1 of every store is written with ``IF NOT EXISTS``: it adopts a file from before the numbers and keeps its rows.

Rules for a new migration: append ``(next number, name, steps)``; never edit or renumber one already shipped; each step
must work on a file at the version before. And it only adds: the student can go back to the previous app, which must
still read and write the file (docs/packaging_plan.md, 8f). A file newer than this code knows is left alone.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Sequence

Step = str | Callable[[sqlite3.Connection], object]  # a statement, or a function where SQL alone will not do
Migration = tuple[int, str, tuple[Step, ...]]
VERSION_DDL = """CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"""
ready: set[str] = set()  # the files this process has brought up to date


def current_version(conn: sqlite3.Connection) -> int:
    """The highest applied migration, 0 for a file without ``schema_version`` (new or made before it)."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_version'").fetchone():
        return 0
    return conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_version").fetchone()[0]


def migrate(conn: sqlite3.Connection, migrations: Sequence[Migration]) -> list[int]:
    """Apply the unapplied migrations in order, all in one write transaction; return their numbers.

    ``BEGIN IMMEDIATE`` takes the write lock before the version is read, so a second process (the MCP server) waits and
    then finds nothing left to do. A failure rolls everything back.
    """
    if conn.in_transaction:
        conn.commit()
    if not migrations or current_version(conn) >= max(number for number, _, _ in migrations):
        return []
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(VERSION_DDL)
        version = current_version(conn)
        applied = []
        for number, name, steps in sorted(migrations, key=lambda migration: migration[0]):
            if number <= version:
                continue
            for step in steps:
                conn.execute(step) if isinstance(step, str) else step(conn)
            conn.execute("INSERT INTO schema_version(version, name, applied_at) VALUES (?, ?, ?)",
                         (number, name, datetime.now(timezone.utc).isoformat()))
            applied.append(number)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return applied


@contextmanager
def open_db(path: Path, *, migrations: Sequence[Migration] = (), timeout: float = 15, row_factory=None, foreign_keys: bool = False):
    path.parent.mkdir(parents=True, exist_ok=True)
    current = str(path) in ready and path.is_file()
    conn = sqlite3.connect(path, timeout=timeout)
    try:
        if not current:
            migrate(conn, migrations)
            ready.add(str(path))
        if row_factory is not None:
            conn.row_factory = row_factory
        if foreign_keys:
            conn.execute("PRAGMA foreign_keys=ON")
        yield conn
        conn.commit()
    finally:
        conn.close()
