"""The numbered migrations of the local calendar store (data/telegram-calendar.sqlite3); how they run and the rules for a
new one: app/core/sqlite_db.py, docs/db_schema.md.

A file made before the numbers has the three tables of migration 1, which adopts them and every row in them (events,
deliveries, chat notices). ``delivery_acknowledgements`` is not a migration on purpose: older versions created it on the
first acknowledgement of a Telegram reminder. Nothing reads it, ``deliveries`` or ``chat_notices`` since Telegram was
removed (2026-12-19).
"""
from __future__ import annotations

from app.core.sqlite_db import Migration

MIGRATIONS: list[Migration] = [
    (1, "events_deliveries_chat_notices", (
        "CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, data TEXT NOT NULL)",
        """CREATE TABLE IF NOT EXISTS deliveries (
          event_id TEXT, occurrence TEXT, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
          retry_at REAL NOT NULL DEFAULT 0, PRIMARY KEY(event_id, occurrence))""",
        "CREATE TABLE IF NOT EXISTS chat_notices (event_id TEXT, occurrence TEXT, PRIMARY KEY(event_id, occurrence))",
    )),
]
