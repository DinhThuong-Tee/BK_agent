"""Freeze chat-store paths and mutable legacy patch points after relocation."""

from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app import chat_postgres, chat_store
from app.core.chat import api as chat_api
from app.core.tasks import task_agent as chat_tasks
from app.db.repositories import chat_store as repository
from app.schemas import ChatRequest
from app.core.settings import ROOT


# Collected from every chat_store.* reference and patch in tests/ and scripts/.
REFERENCED_NAMES = {
    "DB_PATH", "attachment_text", "claim_receipt", "connection",
    "conversations", "get_state", "postgres_url", "put_attachment",
    "put_state", "receipt", "record_exchange", "request_fingerprint", "time",
}


@pytest.mark.real_paths
def test_all_referenced_legacy_names_are_exported():
    assert all(hasattr(chat_store, name) for name in REFERENCED_NAMES)
    assert chat_store.time is repository.time
    assert chat_store.DB_PATH == ROOT / "data" / "chat.sqlite3"
    assert chat_store.connection is repository.connection


def test_db_path_patch_is_used_by_relocated_connection(tmp_path):
    db_path = tmp_path / "chat.db"
    with patch.object(chat_store, "DB_PATH", db_path), \
         patch.object(chat_store, "postgres_url", return_value=""):
        with chat_store.connection():
            pass
    assert db_path.exists()


def test_connection_and_postgres_url_patches_reach_repository():
    calls = []

    @contextmanager
    def fake_connection():
        calls.append("connection")
        yield SimpleNamespace(execute=lambda *_: SimpleNamespace(fetchone=lambda: None))

    with patch.object(chat_store, "postgres_url", return_value=""), \
         patch.object(chat_store, "connection", fake_connection):
        assert chat_store.get_state("session")["pending"] is None
    assert calls == ["connection"]

    with patch.object(chat_store, "postgres_url", return_value="fake-dsn"), \
         patch.object(chat_postgres, "put_state") as put_state:
        chat_store.put_state("session", {"history": []})
    put_state.assert_called_once_with("fake-dsn", "session", {"history": []})


def test_claim_and_put_state_patch_points_reach_callers():
    request = ChatRequest(question="Quy chế?", session_id=uuid4(), request_id=uuid4())
    with patch.object(chat_store, "claim_receipt", return_value=(False, ("different", None))) as claim:
        with pytest.raises(HTTPException) as error:
            chat_api.claim_advisory_request(request)
    assert error.value.status_code == 409
    claim.assert_called_once()

    with patch.object(chat_store, "put_state") as put_state:
        chat_tasks.chat_store.put_state("session", {"pending": None})
    put_state.assert_called_once_with("session", {"pending": None})


def test_time_patch_controls_attachment_expiration_and_session_scope(tmp_path):
    with patch.object(chat_store, "DB_PATH", tmp_path / "chat.db"), \
         patch.object(chat_store, "postgres_url", return_value=""):
        with patch.object(chat_store.time, "time", return_value=1000):
            chat_store.put_attachment("session-a", "attachment", "private text")
            assert chat_store.attachment_text("session-a", "attachment") == "private text"
            assert chat_store.attachment_text("session-b", "attachment") is None
        with patch.object(chat_store.time, "time", return_value=4601):
            assert chat_store.attachment_text("session-a", "attachment") is None
