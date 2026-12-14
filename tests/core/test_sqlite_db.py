"""app.core.sqlite_db.open_db, shared by the chat, calendar, profile and skill stores (Phase 3)."""
import sqlite3

import pytest

from app.core.sqlite_db import open_db

DDL = "CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY);"


def test_creates_folder_and_tables_and_commits(tmp_path):
    path = tmp_path / "nested" / "store.sqlite3"
    with open_db(path, ddl=DDL) as conn:
        conn.execute("INSERT INTO items VALUES ('a')")
    with open_db(path, ddl=DDL, row_factory=sqlite3.Row) as conn:
        assert [row["id"] for row in conn.execute("SELECT id FROM items")] == ["a"]


def test_an_error_rolls_back_and_closes(tmp_path):
    path = tmp_path / "store.sqlite3"
    with pytest.raises(RuntimeError):
        with open_db(path, ddl=DDL) as conn:
            conn.execute("INSERT INTO items VALUES ('lost')")
            raise RuntimeError("stop")
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")  # closed
    with open_db(path, ddl=DDL) as conn:
        assert conn.execute("SELECT count(*) FROM items").fetchone()[0] == 0


def test_a_deleted_file_gets_its_tables_back(tmp_path):
    path = tmp_path / "store.sqlite3"
    with open_db(path, ddl=DDL):
        pass
    path.unlink()
    with open_db(path, ddl=DDL) as conn:
        assert conn.execute("SELECT count(*) FROM items").fetchone()[0] == 0


def test_foreign_keys_are_opt_in(tmp_path):
    with open_db(tmp_path / "a.sqlite3", foreign_keys=True) as conn:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    with open_db(tmp_path / "b.sqlite3") as conn:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 0
