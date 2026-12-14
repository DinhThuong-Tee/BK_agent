"""Legacy PostgreSQL patch points must reach relocated storage functions."""

from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

from app import chat_postgres, chat_store
from app.db.repositories import chat_postgres as repository


def test_postgres_connection_patch_is_used_by_relocated_functions():
    calls = []

    @contextmanager
    def fake_connection(dsn):
        calls.append(dsn)
        yield SimpleNamespace(execute=lambda *_: SimpleNamespace(fetchone=lambda: None))

    with patch.object(chat_postgres, "connection", fake_connection):
        assert chat_postgres.get_state("fake-dsn", "session") == {
            "pending": None, "history": [], "listed": [],
        }
    assert calls == ["fake-dsn"]
    assert chat_postgres.get_state is repository.get_state


def test_postgres_method_patches_still_receive_chat_store_calls():
    with patch.object(chat_store, "postgres_url", return_value="fake-dsn"), \
         patch.object(chat_postgres, "put_state") as put_state, \
         patch.object(chat_postgres, "claim_receipt", return_value=(True, ("fp", None))) as claim:
        chat_store.put_state("session", {"history": []})
        assert chat_store.claim_receipt("session", "request", "fp") == (True, ("fp", None))
    put_state.assert_called_once_with("fake-dsn", "session", {"history": []})
    claim.assert_called_once_with("fake-dsn", "session", "request", "fp")
