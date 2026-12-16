"""Calendar reading and draft previews through /v1/chat: clock edges, nothing saved before "chốt", no token write.

The switches and trusted handler these tests used to compare against were removed in Phase 2 of
docs/improvement_plan.md; the parity they checked is now the only path.
"""

import socket
from contextlib import contextmanager
from datetime import datetime, timedelta
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app import chat_store
from app.core.tasks import intents as task_intents
from app.skill_runtime.connections import google_calendar
from app.skill_runtime.personal_calendar import telegram_calendar
from mcp_servers.services.study_profile import private_graph
from app.main import app
from app.core.tasks.intent_schema import Intent


SESSION = "33333333-3333-4333-8333-333333333333"
REQUEST = "44444444-4444-4444-8444-444444444444"
TASK_ID = UUID("55555555-5555-4555-8555-555555555555")


@contextmanager
def no_external_calls():
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex
    attempts = []

    def allowed(address):
        return isinstance(address, tuple) and address[0] in {"127.0.0.1", "::1", "localhost"}

    def connect(sock, address):
        if not allowed(address):
            attempts.append(address)
            raise AssertionError("external network forbidden")
        return original_connect(sock, address)

    def connect_ex(sock, address):
        if not allowed(address):
            attempts.append(address)
            raise AssertionError("external network forbidden")
        return original_connect_ex(sock, address)

    with patch.object(socket.socket, "connect", connect), \
         patch.object(socket.socket, "connect_ex", connect_ex), \
         patch.object(telegram_calendar, "api", side_effect=AssertionError("Telegram forbidden")), \
         patch.object(telegram_calendar, "start_worker", side_effect=AssertionError("worker forbidden")), \
         patch.object(google_calendar, "publish_chat_events", side_effect=AssertionError("Google write forbidden")), \
         patch.object(google_calendar, "remove_calendar_events", side_effect=AssertionError("Google delete forbidden")), \
         patch.object(task_intents, "OpenAI", side_effect=AssertionError("model forbidden")):
        yield
    assert not attempts


def chat_once(question):
    payload = {"question": question, "session_id": SESSION, "request_id": REQUEST}
    client = TestClient(app)  # Do not enter lifespan: the real worker must never start.
    first = client.post("/v1/chat", json=payload)
    assert first.status_code == 200, first.text
    state = chat_store.get_state(SESSION)
    receipt = chat_store.receipt(SESSION, REQUEST)
    replay = client.post("/v1/chat", json=payload)
    assert replay.status_code == 200
    assert replay.json() == first.json()
    assert chat_store.receipt(SESSION, REQUEST) == receipt
    assert chat_store.get_state(SESSION) == state
    assert first.request.method == replay.request.method == "POST"
    assert first.request.url.path == replay.request.url.path == "/v1/chat"
    return first.json(), state, receipt


@pytest.mark.parametrize("now", [
    datetime.fromisoformat("2026-11-02T00:05:00+07:00"),  # Monday
    datetime.fromisoformat("2026-11-03T00:00:00+07:00"),  # Midnight
    datetime.fromisoformat("2026-11-30T23:55:00+07:00"),  # Month end
    datetime.fromisoformat("2026-12-31T23:55:00+07:00"),  # Year end
])
def test_telegram_read_clock_edges_state_and_receipt(tmp_path, now):
    intent = Intent(action="calendar_list")
    for _ in (1,):
        with patch.object(chat_store, "DB_PATH", tmp_path / f"chat.sqlite3"), \
             patch.object(chat_store, "postgres_url", return_value=""), \
             patch.object(private_graph, "DB_PATH", tmp_path / f"graph.sqlite3"), \
             patch.object(telegram_calendar, "DB_PATH", tmp_path / f"calendar.sqlite3"), \
             patch.object(task_intents, "extract", return_value=intent.model_copy(deep=True)), \
             patch("app.core.tasks.task_agent.DEFAULT_CALENDAR_PROVIDER", "telegram"), \
             patch("app.core.tasks.task_agent.now_local", return_value=now), \
             patch("app.core.tasks.task_agent.uuid4", return_value=TASK_ID), \
             no_external_calls():
            response, state, receipt = chat_once("Đọc lịch cá nhân")
            assert response["task_status"] == "done"
            assert str(now.date()) in response["answer"]
            assert {"type": "builtin_skill", "skill_id": "personal-calendar"} in response["actions"]


@pytest.mark.parametrize("provider", ["telegram", "google"])
@pytest.mark.parametrize("now", [
    datetime.fromisoformat("2026-11-02T00:05:00+07:00"),
    datetime.fromisoformat("2026-11-03T00:00:00+07:00"),
    datetime.fromisoformat("2026-11-30T23:55:00+07:00"),
    datetime.fromisoformat("2026-12-31T23:55:00+07:00"),
])
def test_preview_saves_no_event_before_confirm(tmp_path, provider, now):
    day = (now + timedelta(days=1)).date().isoformat()
    intent = Intent(action="calendar_add", calendar_provider=provider, events=[{
        "title": "Ôn thi", "day": day, "start": "09:00", "end": "10:00",
    }])
    for _ in (1,):
        with patch.object(chat_store, "DB_PATH", tmp_path / f"chat-{provider}.sqlite3"), \
             patch.object(chat_store, "postgres_url", return_value=""), \
             patch.object(private_graph, "DB_PATH", tmp_path / f"graph-{provider}.sqlite3"), \
             patch.object(telegram_calendar, "DB_PATH", tmp_path / f"calendar-{provider}.sqlite3"), \
             patch.object(task_intents, "extract", return_value=intent.model_copy(deep=True)), \
             patch("app.core.tasks.task_agent.now_local", return_value=now), \
             patch("app.core.tasks.task_agent.uuid4", return_value=TASK_ID), \
             patch.object(telegram_calendar, "save_events", side_effect=AssertionError("saved before chốt")), \
             patch.object(private_graph, "index_event", side_effect=AssertionError("indexed before chốt")), \
             no_external_calls():
            response, state, receipt = chat_once("Thêm lịch ôn thi ngày " + day)
            assert response["task_status"] == "awaiting_confirmation"
            assert "Bảng lịch tổng hợp" in response["answer"]
            assert "Ôn thi" in response["answer"]
            assert {"type": "builtin_skill", "skill_id": "personal-calendar"} in response["actions"]
            assert state["pending"]["awaiting_confirmation"] is True
            assert telegram_calendar.all_events() == []
            assert private_graph.schedule() == []


def test_google_read_never_saves_token(tmp_path):
    now = datetime.fromisoformat("2026-11-02T10:00:00+07:00")
    events = []
    intent = Intent(action="calendar_list", calendar_provider="google")
    for _ in (1,):
        token = tmp_path / f"fake-token"
        token.write_text("test-only", encoding="ascii")
        events.clear()

        def fake_read(*args):
            events.append("provider_read")
            return [{"id": "google-test", "title": "Họp nhóm",
                     "start": {"dateTime": "2026-11-03T09:00:00+07:00"},
                     "end": {"dateTime": "2026-11-03T10:00:00+07:00"}}]

        with patch.object(chat_store, "DB_PATH", tmp_path / f"chat-google.sqlite3"), \
             patch.object(chat_store, "postgres_url", return_value=""), \
             patch.object(private_graph, "DB_PATH", tmp_path / f"graph-google.sqlite3"), \
             patch.object(google_calendar, "TOKEN_FILE", token), \
             patch.object(google_calendar, "read_calendar", side_effect=fake_read) as read, \
             patch.object(google_calendar, "save_credentials", side_effect=AssertionError("token write")), \
             patch.object(task_intents, "extract", return_value=intent.model_copy(deep=True)), \
             patch("app.core.tasks.task_agent.now_local", return_value=now), \
             patch("app.core.tasks.task_agent.uuid4", return_value=TASK_ID), \
             no_external_calls():
            response, state, receipt = chat_once("Đọc lịch Google")
            read.assert_called_once()
            assert events == ["provider_read"]
            assert "Họp nhóm" in response["answer"]
