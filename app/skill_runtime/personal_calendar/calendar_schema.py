"""Numbered migrations of the local calendar store (data/telegram-calendar.sqlite3), recorded in ``schema_version``.

Only this store has them; the other SQLite files (chat, skills, private graph) still create their tables with
``CREATE … IF NOT EXISTS`` on every open (docs/db_schema.md). PostgreSQL has its own runner (app/db/runner.py).

A file made before this module has the three tables of migration 1 and no ``schema_version``: migration 1 is
written with ``IF NOT EXISTS``, so it adopts those tables and every row in them (events, deliveries, chat
notices, and the acknowledgements the review route adds) stays as it is. ``delivery_acknowledgements`` is not a
migration on purpose: older versions created it on the first acknowledgement of a Telegram
reminder. Nothing reads it, ``deliveries`` or ``chat_notices`` since Telegram was removed (2026-12-19).

Rules for a new migration: append ``(next number, name, statements)``; never edit or renumber one already
shipped; each statement must work on a file at the previous version. A file at a version newer than this code
knows (a newer app ran on it) is left alone.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

MIGRATIONS: list[tuple[int, str, tuple[str, ...]]] = [
    (1, "events_deliveries_chat_notices", (
        "CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, data TEXT NOT NULL)",
        """CREATE TABLE IF NOT EXISTS deliveries (
          event_id TEXT, occurrence TEXT, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
          retry_at REAL NOT NULL DEFAULT 0, PRIMARY KEY(event_id, occurrence))""",
        "CREATE TABLE IF NOT EXISTS chat_notices (event_id TEXT, occurrence TEXT, PRIMARY KEY(event_id, occurrence))",
    )),
]

VERSION_DDL = """CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"""


def current_version(conn: sqlite3.Connection) -> int:
    """The highest applied migration, 0 for a file without ``schema_version`` (new or made before it)."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_version'").fetchone():
        return 0
    return conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_version").fetchone()[0]


def migrate(conn: sqlite3.Connection, migrations=None) -> list[int]:
    """Apply the unapplied migrations in order, all in one write transaction; return their numbers.

    ``BEGIN IMMEDIATE`` takes the write lock before the version is read, so a second process (the reminder
    worker of another app instance) waits and then finds nothing left to do. A failure rolls everything back.
    """
    migrations = MIGRATIONS if migrations is None else migrations
    if conn.in_transaction:
        conn.commit()
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(VERSION_DDL)
        version = current_version(conn)
        applied = []
        for number, name, statements in sorted(migrations):
            if number <= version:
                continue
            for statement in statements:
                conn.execute(statement)
            conn.execute("INSERT INTO schema_version(version, name, applied_at) VALUES (?, ?, ?)",
                         (number, name, datetime.now(timezone.utc).isoformat()))
            applied.append(number)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return applied
