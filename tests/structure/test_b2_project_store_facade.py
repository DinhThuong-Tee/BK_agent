"""Project storage reads the chat database path at runtime and honours a patched connection()."""

from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

from app import chat_store
from app.db.repositories import project_store


def test_project_store_reads_chat_store_db_path_at_runtime(tmp_path):
    db_path = tmp_path / "projects.db"
    with patch.object(chat_store, "DB_PATH", db_path), \
         patch.object(chat_store, "postgres_url", return_value=""):
        with project_store.connection() as (conn, placeholder):
            assert placeholder == "?"
            assert conn.execute("SELECT name FROM sqlite_master WHERE name='study_projects'").fetchone()
        assert project_store.project_for_session("unknown-session") is None
    assert db_path.exists()


def test_repository_functions_use_patched_connection():
    calls = []

    @contextmanager
    def fake_connection():
        calls.append("connection")
        yield SimpleNamespace(execute=lambda *_: SimpleNamespace(fetchone=lambda: None)), "?"

    with patch.object(project_store, "connection", fake_connection):
        assert project_store.project_for_session("unknown-session") is None
    assert calls == ["connection"]
