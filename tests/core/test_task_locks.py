"""Per-session task locks and the QLĐT portal's own lock (Phase 4e of docs/lich_su/improvement_plan.md, item R2).

Before: one process-wide lock around every TaskAgent turn, held across model calls, Google requests, Playwright and
the 90-second agent loop, so a slow task in one chat blocked every other chat.
"""
import threading
from unittest.mock import patch
from uuid import uuid4

import pytest

from app import chat_store
from app.core.tasks import task_agent as chat_tasks
from app.core.tasks.helpers import reply
from app.schemas import ChatRequest
from app.skill_runtime.academic_registration import qldt_portal


@pytest.fixture(autouse=True)
def isolated_store(tmp_path, monkeypatch):
    monkeypatch.setattr(chat_store, "DB_PATH", tmp_path / "chat.db")
    monkeypatch.setattr(chat_store, "postgres_url", lambda: "")


def request(session):
    return ChatRequest(question="Thêm lịch học", session_id=session, request_id=uuid4())


def test_a_slow_task_does_not_block_another_session():
    agent = chat_tasks.TaskAgent()
    slow, fast = uuid4(), uuid4()
    entered, release = threading.Event(), threading.Event()

    def handle(req, session):
        if session == str(slow):
            entered.set()
            assert release.wait(5)
        return reply("xong " + session[:4])

    with patch.object(chat_tasks.TaskAgent, "_handle", side_effect=handle):
        worker = threading.Thread(target=agent.handle, args=(request(slow),))
        worker.start()
        assert entered.wait(5)
        done = []
        other = threading.Thread(target=lambda: done.append(agent.handle(request(fast))))
        other.start()
        other.join(2)
        finished_while_blocked = bool(done)
        release.set()
        worker.join(5)
        other.join(5)
    assert finished_while_blocked, "the other session waited for the slow one"


def test_the_same_session_is_still_one_turn_at_a_time():
    agent = chat_tasks.TaskAgent()
    session = uuid4()
    entered, release = threading.Event(), threading.Event()
    calls = []

    def handle(req, session_id):
        calls.append(req.request_id)
        if len(calls) == 1:
            entered.set()
            assert release.wait(5)
        return reply("xong")

    with patch.object(chat_tasks.TaskAgent, "_handle", side_effect=handle):
        first = threading.Thread(target=agent.handle, args=(request(session),))
        first.start()
        assert entered.wait(5)
        second = threading.Thread(target=agent.handle, args=(request(session),))
        second.start()
        second.join(1)
        overlapped = len(calls) > 1
        release.set()
        first.join(5)
        second.join(5)
    assert not overlapped and len(calls) == 2


class SlowPortal(qldt_portal.QldtPortal):
    def __init__(self):
        super().__init__()
        self.started, self.release = threading.Event(), threading.Event()

    def _slow(self):
        self.started.set()
        assert self.release.wait(5)
        return {"status": "finished"}


def test_a_second_portal_operation_is_told_to_wait():
    portal = SlowPortal()
    results = []
    worker = threading.Thread(target=lambda: results.append(portal.run("slow")))
    worker.start()
    assert portal.started.wait(5)
    busy = portal.run("slow")
    portal.release.set()
    worker.join(5)
    assert busy["status"] == "busy" and "Chưa gửi gì" in busy["message"]
    assert results == [{"status": "finished"}]
    portal.release.clear()
    portal.release.set()
    assert portal.run("slow") == {"status": "finished"}


def test_a_portal_timeout_says_the_result_is_unknown_and_stays_busy(monkeypatch):
    monkeypatch.setattr(qldt_portal, "RUN_TIMEOUT", 0.2)
    portal = SlowPortal()
    result = portal.run("slow")
    assert result["status"] == "timeout" and "chưa rõ" in result["message"]
    assert portal.run("slow")["status"] == "busy"  # the browser thread is still working
    portal.release.set()
    portal.executor.submit(lambda: None).result(5)  # wait for the slow operation to end
    assert portal.busy.acquire(blocking=False)
    portal.busy.release()
