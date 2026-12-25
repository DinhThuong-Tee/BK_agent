"""BK-Agent bước 3: typed steps of a chat turn, saved with the answer, and a Dừng that stops only where nothing has
been written yet (docs/desktop_agent_plan.md)."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import chat_store
from app.agent import confirmations
from app.core import progress
from app.core.agent import runtime as agent_runtime
from app.core.chat import api as chat_api
from app.core.tasks.task_agent import TaskAgent, agent
from app.core.progress import Stopped, Turn, checkpoint, report, reporting_to
from app.core.tasks.intent_schema import Intent
from app.main import app
from app.schemas import ChatRequest
from tests.agent.fake_writer import writing
from tests.chat.test_chat_stream import answer, events


def noop(kind, payload):
    pass


# --- the turn's steps ----------------------------------------------------------------------------------------------

def test_each_report_opens_a_step_and_closes_the_one_before():
    turn = Turn()
    seen = []
    with reporting_to(lambda kind, payload: seen.append((kind, payload)), turn):
        report("Đang hiểu yêu cầu…")
        report("Đọc lịch")
    assert seen == [("status", "Đang hiểu yêu cầu…"),
                    ("step", {"id": 1, "kind": "tool_call", "title": "Đang hiểu yêu cầu…", "state": "running"}),
                    ("status", "Đọc lịch"),
                    ("step", {"id": 1, "kind": "tool_call", "title": "Đang hiểu yêu cầu…", "state": "done"}),
                    ("step", {"id": 2, "kind": "tool_call", "title": "Đọc lịch", "state": "running"})]
    assert [step["state"] for step in turn.snapshot()] == ["done", "done"]
    assert turn.steps[-1]["state"] == "running"  # the snapshot is a copy


def test_a_draft_to_confirm_adds_the_approval_step():
    turn = Turn()
    with reporting_to(noop, turn):
        report("Lập bản nháp lịch")
        saved = progress.with_steps({"answer": "x", "actions": [{"type": "confirm_draft", "draft_id": "d"}]})
    assert saved["steps"][-1] == {"id": 2, "kind": "approval_request", "title": "Chờ bạn duyệt", "state": "waiting"}


def test_without_a_stream_nothing_changes():
    report("Không ai nghe")
    checkpoint()  # no turn: never stops
    assert progress.steps() == [] and progress.with_steps({"answer": "x"}) == {"answer": "x"}


def test_checkpoint_stops_only_after_dung():
    turn = Turn()
    with reporting_to(noop, turn):
        checkpoint()
        turn.stop.set()
        with pytest.raises(Stopped):
            checkpoint()
    assert not issubclass(Stopped, Exception)  # the pipeline's "except Exception" fallbacks let it through


def test_interruptible_is_the_call_itself_until_dung():
    assert progress.interruptible(lambda: 41 + 1) == 42  # no turn: a plain call
    turn = Turn()
    with reporting_to(noop, turn):
        assert progress.interruptible(lambda: "đọc xong") == "đọc xong"
        with pytest.raises(ValueError):
            progress.interruptible(lambda: (_ for _ in ()).throw(ValueError("model hỏng")))
        turn.stop.set()
        ran = []
        with pytest.raises(Stopped):  # already stopped: the slow step does not start
            progress.interruptible(lambda: ran.append(1))
        assert ran == []


def test_dung_ends_a_slow_read_at_once_and_drops_its_result():
    """A model call of 30 s: Dừng returns within a poll, not when the call ends (the student can send again)."""
    turn = Turn()
    started, release, finished = threading.Event(), threading.Event(), threading.Event()
    seen_turn = []

    def slow_model_call():
        seen_turn.append(progress._turn.get())  # the left step still runs with this turn's context
        started.set()
        release.wait(30)
        finished.set()
        return "câu trả lời muộn"

    threading.Timer(0.05, lambda: started.wait(5) and turn.stop.set()).start()
    clock = time.monotonic()
    with reporting_to(noop, turn), pytest.raises(Stopped):
        progress.interruptible(slow_model_call)
    assert time.monotonic() - clock < 2
    assert seen_turn == [turn] and not finished.is_set()
    release.set()
    assert finished.wait(5)  # left to finish on its own; nobody reads what it returned


# --- the stream and POST /v1/chat/stop ------------------------------------------------------------------------------

def stream_in_background(body: dict) -> tuple[threading.Thread, dict]:
    out: dict = {}

    def run():
        out["response"] = TestClient(app).post("/v1/chat/stream", json=body)
    thread = threading.Thread(target=run)
    thread.start()
    return thread, out


def wait_for(condition, seconds=10.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return False


def test_dung_stops_the_running_turn_at_its_next_checkpoint():
    request_id = str(uuid4())
    reached = threading.Event()

    def slow_chat(request, http_request):
        report("Đang tìm trong quy chế và văn bản của Trường…")
        reached.set()
        wait_for(lambda: chat_api.RUNNING[request_id].stop.is_set())
        checkpoint()
        raise AssertionError("not reached")

    with patch.object(chat_api, "chat", slow_chat):
        thread, out = stream_in_background({"question": "Điều kiện tốt nghiệp?", "request_id": request_id})
        assert reached.wait(10)
        client = TestClient(app)
        assert client.post("/v1/chat/stop", json={"request_id": request_id}).json() == {"stopping": True}
        thread.join(20)
    final = events(out["response"])[-1]
    assert final[0] == "final" and final[1]["task_status"] == "stopped"
    assert "Chưa thực hiện thay đổi nào" in final[1]["answer"]
    assert final[1]["steps"][-1]["state"] == "stopped"
    assert request_id not in chat_api.RUNNING
    assert client.post("/v1/chat/stop", json={"request_id": request_id}).json() == {"stopping": False}


def test_dung_during_a_model_call_frees_the_session_for_the_next_message():
    """The stream answers "stopped" while the model is still thinking, and the same chat takes a new message at once
    instead of "Phiên này đang xử lý một yêu cầu khác"."""
    session, request_id = str(uuid4()), str(uuid4())
    in_model, release = threading.Event(), threading.Event()

    @chat_api.serialize_session
    def chat_with_a_slow_model(request, http_request):
        if request.question == "Câu tiếp theo":
            return answer("Trả lời câu tiếp theo.")
        report("Tra cứu quy chế sinh viên: “điều kiện tốt nghiệp”")

        def model():
            in_model.set()
            release.wait(30)
            return answer("quá muộn")
        return progress.interruptible(model)

    try:
        with patch.object(chat_api, "chat", chat_with_a_slow_model), patch.object(chat_api, "require_local_json"):
            thread, out = stream_in_background({"question": "Điều kiện tốt nghiệp?", "session_id": session,
                                                "request_id": request_id})
            assert in_model.wait(10)
            client = TestClient(app)
            clock = time.monotonic()
            assert client.post("/v1/chat/stop", json={"request_id": request_id}).json() == {"stopping": True}
            thread.join(10)
            assert time.monotonic() - clock < 3 and not release.is_set()
            final = events(out["response"])[-1]
            assert final[0] == "final" and final[1]["task_status"] == "stopped"
            following = events(client.post("/v1/chat/stream", json={
                "question": "Câu tiếp theo", "session_id": session, "request_id": str(uuid4())}))[-1]
            assert following[1]["answer"] == "Trả lời câu tiếp theo."
    finally:
        release.set()


def test_stop_is_refused_from_another_site():
    response = TestClient(app).post("/v1/chat/stop", json={"request_id": str(uuid4())},
                                    headers={"Origin": "https://evil.example"})
    assert response.status_code == 403


def test_a_stopped_read_only_turn_gives_its_receipt_back():
    """A regulations answer stopped before the model: "Thử lại" runs it again instead of "đang được xử lý"."""
    session, request_id = str(uuid4()), str(uuid4())
    request = ChatRequest(question="Điều kiện tốt nghiệp?", session_id=session, request_id=request_id)

    @chat_api.serialize_session
    def stopped_after_claim(request, http_request):
        assert chat_api.claim_advisory_request(request) is None
        assert chat_store.receipt(session, request_id) is not None
        raise Stopped()

    with patch.object(chat_api, "require_local_json"), pytest.raises(Stopped):
        stopped_after_claim(request, None)
    assert chat_store.receipt(session, request_id) is None


def test_steps_are_saved_with_the_history():
    session, request_id = str(uuid4()), str(uuid4())
    request = ChatRequest(question="Điều kiện tốt nghiệp?", session_id=session, request_id=request_id)
    turn = Turn()
    with reporting_to(noop, turn):
        report("Đang soạn câu trả lời có trích dẫn…")
        agent.remember_advisory(request, answer("Cần đủ tín chỉ."))
    saved = chat_store.transcript(session)[-1]["payload"]
    assert saved["steps"] == [{"id": 1, "kind": "tool_call", "title": "Đang soạn câu trả lời có trích dẫn…",
                               "state": "done"}]
    assert json.loads(chat_store.receipt(session, request_id)[1])["steps"] == saved["steps"]


# --- the agent loop ------------------------------------------------------------------------------------------------

def test_agent_loop_reports_its_tools_and_a_stop_restores_the_chat_state():
    now = datetime.fromisoformat("2026-10-23T12:00:00+07:00")
    session = str(uuid4())
    old_draft = {"id": "old-draft", "intent": {"action": "calendar_add"}, "expires_at": (now + timedelta(minutes=10)).isoformat()}
    state = {"pending": dict(old_draft), "history": [{"role": "user", "text": "trước đó"}]}
    before = json.loads(json.dumps(state))
    turn = Turn()
    calls = []

    def decide(context, timeout):
        calls.append(context["observations"])
        if len(calls) == 1:
            return agent_runtime.Decision(tool="read_schedule", arguments={"from_day": "2026-10-24", "to_day": "2026-10-24"})
        turn.stop.set()  # Dừng while the model chooses the second tool
        return agent_runtime.Decision(tool="read_graph", arguments={"query": ""})

    with patch.object(agent_runtime, "decide", side_effect=decide), reporting_to(noop, turn), pytest.raises(Stopped):
        agent_runtime.run(TaskAgent(), Intent(action="agent_run"), state, session, now, "Tìm giờ học tối mai")
    # The old draft is back and no half-made draft is left; the run keeps the read that finished, for "tiếp tục".
    run = state.pop("agent_run")
    assert state == before
    assert run["status"] == "interrupted" and run["failure_type"] == "stopped" and run["goal"] == "Tìm giờ học tối mai"
    assert [item["tool"] for item in run["trace"]] == ["read_schedule"]
    assert chat_store.get_state(session) == {**before, "agent_run": run}
    assert turn.resumable
    # Titles carry what this run did (owner, 2026-11-30), and the detail what the tool found.
    assert [step["title"] for step in turn.steps] == ["Đọc lịch 24/10–24/10 (trên máy)", "Đọc hồ sơ học tập"]
    assert turn.steps[0]["detail"].endswith(" lịch")


def run_until_stopped(decide, state, session, turn):
    now = datetime.fromisoformat("2026-10-23T12:00:00+07:00")
    with patch.object(agent_runtime, "decide", side_effect=decide), reporting_to(noop, turn), pytest.raises(Stopped):
        agent_runtime.run(TaskAgent(), Intent(action="agent_run"), state, session, now, "Tìm giờ học tối mai")


def test_a_run_stopped_before_its_first_step_leaves_nothing():
    session, turn = str(uuid4()), Turn()
    state = {"pending": None, "history": []}

    def decide(context, timeout):
        turn.stop.set()
        return agent_runtime.Decision(tool="read_graph", arguments={"query": ""})
    run_until_stopped(decide, state, session, turn)
    assert state == {"pending": None, "history": []} and not turn.resumable


def test_a_failed_model_keeps_the_run_and_tiep_tuc_goes_on_from_its_reads():
    from app.core.models import router as model_router

    session, turn = str(uuid4()), Turn()
    state = {"pending": None, "history": []}
    calls = []

    def decide(context, timeout):
        calls.append(context["observations"])
        if len(calls) == 1:
            return agent_runtime.Decision(tool="read_schedule", arguments={"from_day": "2026-10-24", "to_day": "2026-10-24"})
        raise model_router.ModelFailed("Model A gặp lỗi: hết thời gian chờ.")
    run_until_stopped(decide, state, session, turn)
    run = state["agent_run"]
    assert run["status"] == "interrupted" and run["failure_type"] == "ModelFailed" and turn.resumable

    # "tiếp tục" once the model works again: the same run, and the model sees the read it already made.
    seen = []

    def decide_again(context, timeout):
        seen.append(context["observations"])
        return agent_runtime.Decision(tool="finish", arguments={})
    with patch.object(agent_runtime, "decide", side_effect=decide_again), writing(), \
            patch("app.core.tasks.task_agent.now_local", return_value=datetime.fromisoformat("2026-10-23T12:00:00+07:00")):
        TaskAgent().execute(Intent(action="resume"), state, session)
    assert state["agent_run"]["id"] == run["id"] and state["agent_run"]["status"] == "completed"
    assert [item["tool"] for item in seen[0]] == ["read_schedule"]


def test_the_stopped_answer_says_tiep_tuc_when_the_run_was_kept():
    request_id = str(uuid4())
    reached = threading.Event()

    def chat_keeping_a_run(request, http_request):
        report("Đọc lịch 24/10–24/10 (trên máy)")
        progress.keep_for_resume()
        reached.set()
        wait_for(lambda: chat_api.RUNNING[request_id].stop.is_set())
        checkpoint()

    with patch.object(chat_api, "chat", chat_keeping_a_run):
        thread, out = stream_in_background({"question": "Tìm giờ học tối mai", "request_id": request_id})
        assert reached.wait(10)
        TestClient(app).post("/v1/chat/stop", json={"request_id": request_id})
        thread.join(20)
    final = events(out["response"])[-1][1]
    assert final["task_status"] == "stopped" and final["answer"] == chat_api.STOPPED_KEPT_ANSWER


def test_a_failed_model_answer_says_tiep_tuc_when_the_run_was_kept():
    request = ChatRequest(question="Tìm giờ học tối mai")
    with reporting_to(noop, Turn()):
        assert chat_api.model_failed(request, "Model A gặp lỗi.").answer == "Model A gặp lỗi."
        progress.keep_for_resume()
        assert chat_api.model_failed(request, "Model A gặp lỗi.").answer == (
            "Model A gặp lỗi." + chat_api.RESUME_AFTER_MODEL_FAILED)


# --- approval ------------------------------------------------------------------------------------------------------

def test_a_confirmation_with_another_hash_is_refused():
    now = datetime.fromisoformat("2026-10-23T12:00:00+07:00")
    pending = {"id": "d1", "intent": {"action": "calendar_add"}, "prepared": [{"title": "Học"}]}
    shown = confirmations.confirm_action(pending, now)
    assert confirmations.refusal(pending, "d1", shown["draft_hash"], now) is None
    assert confirmations.refusal(pending, "d1", "0" * 64, now) == (confirmations.CHANGED, False)
    pending["prepared"] = [{"title": "Học"}, {"title": "Thêm buổi"}]  # the draft changed after it was shown
    assert confirmations.refusal(pending, "d1", shown["draft_hash"], now) == (confirmations.CHANGED, False)


# --- failed steps, step times and the trace link (2026-12-18, web/src/chat/Steps.tsx) ---------------------------------

def test_a_refused_read_closes_its_step_failed_with_the_tools_words():
    turn = Turn()
    seen = []
    with reporting_to(lambda kind, payload: seen.append((kind, payload)), turn):
        report("Đọc lịch Google")
        progress.failed("Google chưa kết nối")
        report("Đọc lịch trên máy")
    assert [(step["title"], step["state"]) for step in turn.snapshot()] == [
        ("Đọc lịch Google", "failed"), ("Đọc lịch trên máy", "done")]
    assert turn.steps[0]["detail"] == "Google chưa kết nối"
    assert ("step", {"id": 1, "kind": "tool_call", "title": "Đọc lịch Google", "state": "failed",
                     "detail": "Google chưa kết nối"}) in seen


def test_only_a_step_of_a_second_or_more_carries_its_time():
    turn = Turn()
    clock = iter([100.0, 100.2, 100.2, 102.7])
    with patch.object(progress.time, "monotonic", lambda: next(clock)), reporting_to(noop, turn):
        report("Nhanh")   # begins at 100.0
        report("Chậm")    # closes Nhanh at 100.2 (200 ms), begins at 100.2
        steps = turn.snapshot()  # Chậm still running at 102.7: 2 500 ms
    assert "ms" not in steps[0]
    assert steps[1]["ms"] == 2500


def test_the_trace_link_is_saved_with_the_answer():
    turn = Turn()
    with reporting_to(noop, turn):
        report("Tìm trong quy chế")
        progress.note_trace("http://localhost:3000/project/p1/traces/t1")
        saved = progress.with_steps({"answer": "x", "actions": []})
    assert saved["trace_url"] == "http://localhost:3000/project/p1/traces/t1"
    progress.note_trace("http://localhost:3000/x")  # outside a turn: nothing happens
