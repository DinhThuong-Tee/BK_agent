"""Numbered migrations of the calendar store (calendar_schema): an old file keeps every row, nothing runs twice."""

import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pytest

from app.skill_runtime.personal_calendar import calendar_schema
from app.skill_runtime.personal_calendar import telegram_calendar as tg

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "calendar_store_v0.sql"
TABLES = ("events", "deliveries", "chat_notices", "delivery_acknowledgements")


def old_store(path):
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript(FIXTURE.read_text(encoding="utf-8"))
        conn.commit()
    return path


def rows(path):
    with closing(sqlite3.connect(path)) as conn:
        return {table: conn.execute(f"SELECT * FROM {table} ORDER BY 1, 2").fetchall() for table in TABLES}


def versions(path):
    with closing(sqlite3.connect(path)) as conn:
        return [row[0] for row in conn.execute("SELECT version FROM schema_version ORDER BY version")]


@pytest.fixture
def store(tmp_path):
    db = tmp_path / "telegram-calendar.sqlite3"
    with patch.object(tg, "DB_PATH", db), patch.object(tg, "schema_ready", set()):
        yield db


def test_old_store_is_adopted_by_migration_one_without_losing_rows(store):
    old_store(store)
    before = rows(store)
    assert before["deliveries"] and before["delivery_acknowledgements"]
    with closing(sqlite3.connect(store)) as conn:
        assert calendar_schema.current_version(conn) == 0

    with tg.connection() as conn:
        assert calendar_schema.current_version(conn) == len(calendar_schema.MIGRATIONS)

    assert rows(store) == before
    assert versions(store) == [number for number, _, _ in calendar_schema.MIGRATIONS]
    # The old store keeps working through the store's own functions.
    assert [event["id"] for event in tg.all_events()] == ["ev-old"]
    with tg.connection() as conn:
        conn.execute("INSERT INTO deliveries VALUES ('ev-old', '2026-11-17T08:00:00+07:00', 'sent', 1, 0)")
    assert len(rows(store)["deliveries"]) == 3


def test_migrations_run_once_per_file(store):
    old_store(store)
    with closing(sqlite3.connect(store)) as conn:
        assert calendar_schema.migrate(conn) == [1]
        assert calendar_schema.migrate(conn) == []
    tg.schema_ready.clear()
    with tg.connection():
        pass
    assert versions(store) == [1]


def test_new_store_gets_the_tables_and_a_version(store):
    assert not store.exists()
    with tg.connection() as conn:
        conn.execute("INSERT INTO events VALUES ('new', '{}')")
    with closing(sqlite3.connect(store)) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"events", "deliveries", "chat_notices", "schema_version"} <= tables
    assert "delivery_acknowledgements" not in tables  # still made by the first acknowledgement only
    assert versions(store) == [1]


def test_later_migration_applies_in_order_on_old_and_current_files(tmp_path):
    extra = calendar_schema.MIGRATIONS + [
        (3, "third", ("ALTER TABLE events ADD COLUMN third TEXT",)),
        (2, "second", ("CREATE INDEX IF NOT EXISTS deliveries_status_idx ON deliveries(status)",)),
    ]
    old = old_store(tmp_path / "old.sqlite3")
    before = rows(old)
    with closing(sqlite3.connect(old)) as conn:
        assert calendar_schema.migrate(conn, extra) == [1, 2, 3]
    current = tmp_path / "current.sqlite3"
    with closing(sqlite3.connect(current)) as conn:
        assert calendar_schema.migrate(conn) == [1]
        assert calendar_schema.migrate(conn, extra) == [2, 3]
        columns = [row[1] for row in conn.execute("PRAGMA table_info(events)")]
    assert columns == ["id", "data", "third"]
    assert versions(old) == versions(current) == [1, 2, 3]
    after = rows(old)
    assert after["events"] == [row + (None,) for row in before["events"]]
    assert {table: after[table] for table in TABLES[1:]} == {table: before[table] for table in TABLES[1:]}


def test_failed_migration_rolls_back_and_keeps_version(tmp_path):
    old = old_store(tmp_path / "old.sqlite3")
    before = rows(old)
    broken = calendar_schema.MIGRATIONS + [
        (2, "broken", ("CREATE TABLE extra (x)", "INSERT INTO missing_table VALUES (1)")),
    ]
    with closing(sqlite3.connect(old)) as conn:
        with pytest.raises(sqlite3.OperationalError):
            calendar_schema.migrate(conn, broken)
        assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name IN ('extra', 'schema_version')").fetchone()
    assert rows(old) == before


def test_store_from_a_newer_app_is_left_alone(store):
    old_store(store)
    with closing(sqlite3.connect(store)) as conn:
        calendar_schema.migrate(conn, calendar_schema.MIGRATIONS + [(9, "future", ())])
    with tg.connection():
        pass
    assert versions(store) == [1, 9]
