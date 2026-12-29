"""app.core.sqlite_db, shared by the chat, calendar, profile and skill stores (Phase 3); numbered migrations: 8f."""
import re
import sqlite3
import threading
from contextlib import closing

import pytest

from app.core import sqlite_db
from app.core.sqlite_db import current_version, migrate, open_db
from app.db.repositories.chat_store import CHAT_MIGRATIONS
from app.skill_runtime.custom_skills.skills import SKILL_MIGRATIONS
from app.skill_runtime.personal_calendar.calendar_schema import MIGRATIONS as CALENDAR_MIGRATIONS
from mcp_servers.services.study_profile.private_graph import GRAPH_MIGRATIONS

ADDS = re.compile(r"\s*(CREATE|INSERT|ALTER TABLE \w+ ADD COLUMN)\b")
ITEMS = [(1, "items", ("CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY)",))]


def test_creates_folder_and_tables_and_commits(tmp_path):
    path = tmp_path / "nested" / "store.sqlite3"
    with open_db(path, migrations=ITEMS) as conn:
        conn.execute("INSERT INTO items VALUES ('a')")
    with open_db(path, migrations=ITEMS, row_factory=sqlite3.Row) as conn:
        assert [row["id"] for row in conn.execute("SELECT id FROM items")] == ["a"]


def test_an_error_rolls_back_and_closes(tmp_path):
    path = tmp_path / "store.sqlite3"
    with pytest.raises(RuntimeError):
        with open_db(path, migrations=ITEMS) as conn:
            conn.execute("INSERT INTO items VALUES ('lost')")
            raise RuntimeError("stop")
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")  # closed
    with open_db(path, migrations=ITEMS) as conn:
        assert conn.execute("SELECT count(*) FROM items").fetchone()[0] == 0


def test_a_deleted_file_gets_its_tables_back(tmp_path):
    path = tmp_path / "store.sqlite3"
    with open_db(path, migrations=ITEMS):
        pass
    path.unlink()
    with open_db(path, migrations=ITEMS) as conn:
        assert conn.execute("SELECT count(*) FROM items").fetchone()[0] == 0


def test_the_migrations_run_once_and_a_later_one_on_the_same_file(tmp_path):
    path, runs = tmp_path / "store.sqlite3", []
    more = ITEMS + [(3, "third", (lambda conn: runs.append(conn.execute("SELECT * FROM notes").fetchall()),)),
                    (2, "second", ("CREATE TABLE notes (text TEXT)",))]  # by number, not by place
    with open_db(path, migrations=ITEMS) as conn:
        assert current_version(conn) == 1
    for _ in range(2):
        sqlite_db.ready.clear()  # as in another process
        with open_db(path, migrations=more) as conn:
            assert current_version(conn) == 3
    assert runs == [[]]


def test_a_failed_migration_leaves_the_file_as_it_was(tmp_path):
    path = tmp_path / "store.sqlite3"
    with open_db(path, migrations=ITEMS) as conn:
        conn.execute("INSERT INTO items VALUES ('a')")
    broken = ITEMS + [(2, "broken", ("CREATE TABLE extra (x)", "INSERT INTO nowhere VALUES (1)"))]
    with closing(sqlite3.connect(path)) as conn:
        with pytest.raises(sqlite3.OperationalError):
            migrate(conn, broken)
        assert current_version(conn) == 1 and not conn.execute("SELECT 1 FROM sqlite_master WHERE name='extra'").fetchone()
        assert conn.execute("SELECT id FROM items").fetchall() == [("a",)]


def test_two_programs_open_a_new_file_at_once(tmp_path):
    """The app and the MCP server: one makes the tables, the other finds them made."""
    path, gate, applied = tmp_path / "store.sqlite3", threading.Barrier(4), []

    def program():
        with closing(sqlite3.connect(path, timeout=15)) as conn:
            gate.wait()
            applied.append(migrate(conn, CHAT_MIGRATIONS))
    programs = [threading.Thread(target=program) for _ in range(4)]
    for one in programs:
        one.start()
    for one in programs:
        one.join()
    assert sorted(applied) == [[], [], [], [1]]


@pytest.mark.parametrize("migrations", [CHAT_MIGRATIONS, SKILL_MIGRATIONS, CALENDAR_MIGRATIONS, GRAPH_MIGRATIONS], ids=["chat", "skill", "lịch", "hồ sơ"])
def test_the_app_before_can_still_use_a_file_the_next_one_has_opened(tmp_path, migrations):
    """What the student counts on when going back to the previous app (docs/packaging_plan.md, 8f)."""
    assert [number for number, _, _ in migrations] == list(range(1, len(migrations) + 1))
    for number, name, steps in migrations[1:]:
        assert all(ADDS.match(step) for step in steps if isinstance(step, str)), f"migration {number} ({name}): chỉ được thêm bảng, cột, chỉ mục, dòng"
    path = tmp_path / "store.sqlite3"
    with open_db(path, migrations=[*migrations, (len(migrations) + 1, "future", ("CREATE TABLE future (x)",))]):
        pass
    sqlite_db.ready.clear()
    with open_db(path, migrations=migrations) as conn:
        assert current_version(conn) == len(migrations) + 1


def test_foreign_keys_are_opt_in(tmp_path):
    with open_db(tmp_path / "a.sqlite3", foreign_keys=True) as conn:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    with open_db(tmp_path / "b.sqlite3") as conn:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 0
