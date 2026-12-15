"""ChatRequest.resume: the page goes on after a sign-in without a message the student did not write (owner, 2026-12-15)."""
import json
from contextlib import contextmanager
from types import SimpleNamespace
from uuid import uuid4

from app import chat_postgres, chat_store
from app.db.repositories import chat_postgres as postgres_repo
from app.db.repositories import chat_store as store_repo
from app.schemas import ChatRequest

PAYLOAD = {"answer": "Đã làm tiếp"}


def test_a_resume_question_is_saved_hidden_and_its_answer_shown():
    session = str(uuid4())
    chat_store.record_exchange(session, str(uuid4()), "Tạo lịch họp", {"answer": "Cần đăng nhập Google"})
    chat_store.record_exchange(session, str(uuid4()), "Tiếp tục công việc đang chờ", PAYLOAD, hidden=True)
    assert chat_store.transcript(session) == [
        {"role": "user", "text": "Tạo lịch họp"},
        {"role": "assistant", "text": "Cần đăng nhập Google", "payload": {"answer": "Cần đăng nhập Google"}},
        {"role": "user", "text": "Tiếp tục công việc đang chờ", "hidden": True},
        {"role": "assistant", "text": "Đã làm tiếp", "payload": PAYLOAD},
    ]


def test_postgres_saves_the_hidden_mark_and_reads_it_back(monkeypatch):
    calls = []

    @contextmanager
    def fake_connection(dsn):
        yield SimpleNamespace(execute=lambda sql, params=(): calls.append(params))

    monkeypatch.setattr(chat_postgres, "connection", fake_connection)
    postgres_repo.record_exchange("dsn", "s", "r", "Tiếp tục", PAYLOAD, hidden=True)
    postgres_repo.record_exchange("dsn", "s", "r2", "Câu hỏi", PAYLOAD)
    assert json.loads(calls[0][3]) == {"hidden": True} and calls[2][3] is None
    rows = [("user", "Tiếp tục", '{"hidden": true}'), ("assistant", "Đã làm tiếp", json.dumps(PAYLOAD))]
    assert store_repo.transcript_entries(rows) == [{"role": "user", "text": "Tiếp tục", "hidden": True},
                                                   {"role": "assistant", "text": "Đã làm tiếp", "payload": PAYLOAD}]


def test_resume_is_off_unless_the_page_sets_it():
    assert ChatRequest(question="Tiếp tục").resume is False
    assert ChatRequest(question="Tiếp tục", resume=True).resume is True
