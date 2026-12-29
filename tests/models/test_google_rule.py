"""Google Calendar data stays out of models that may train on it (app/core/models/google_rule.py, app/core/google_data.py;
docs/google_calendar.md, «Model nào được nhận lịch Google»; owner, 2026-12-30)."""
from __future__ import annotations

import json
from datetime import date, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import chat_store
from app.core import google_data
from app.core.agent import runtime as agent_runtime
from app.core.clock import LOCAL_TZ
from app.core.memory import context, dreaming, review, store
from app.core.memory import tool as memory_tool
from app.core.models import google_rule, presets
from app.core.models import router as model_router
from app.core.skills.api import ToolContext
from app.core.tasks.helpers import reply
from app.main import app
from app.skill_runtime.connections import google_calendar
from app.skill_runtime.personal_calendar import agent_tools, calendar_store
from mcp_servers.services.study_profile import private_graph

GEMINI = "https://generativelanguage.googleapis.com/v1beta/openai/"
OPENROUTER = "https://openrouter.ai/api/v1"
OTHER = "https://api.xah.io/v1"
DAY = date(2026, 12, 21)
SECRET = "Khám răng ở phố Huế"
EVENT = {"id": "g1", "title": SECRET, "start": {"dateTime": "2026-12-21T19:00:00+07:00"},
         "end": {"dateTime": "2026-12-21T20:00:00+07:00"}}


@pytest.fixture
def on(monkeypatch):
    """The app as students run it (no MODEL_SOURCE=env)."""
    monkeypatch.setattr(model_router, "dev_env_mode", lambda: False)
    model_router.save_settings(model_router._empty())


@pytest.fixture
def turn():
    token = google_data.begin()
    yield
    google_data.end(token)


@pytest.fixture
def google(tmp_path, monkeypatch):
    """A connected Google Calendar with one event; the list holds one entry per read."""
    token, reads = tmp_path / "token.bin", []
    token.write_bytes(b"x")

    def read_calendar(begin, end, query=""):
        reads.append((begin, end))
        google_data.mark()
        return [EVENT]
    monkeypatch.setattr(google_calendar, "TOKEN_FILE", token)
    monkeypatch.setattr(google_calendar, "read_calendar", read_calendar)
    monkeypatch.setattr(private_graph, "schedule", lambda: [])
    monkeypatch.setattr(calendar_store, "all_events", lambda: [])
    return reads


def use(base: str, **options) -> model_router.Model:
    item = model_router.add_model("llm", "Model thử", "m1", base, "sk-first-1234", options)
    model_router.set_default(item.id)
    return item


def exchange(session: str, question: str, answer: str, how: str | None = None) -> None:
    """An exchange as a turn saves it; ``how``: what its answer holds of Google Calendar."""
    token = google_data.begin()
    if how:
        google_data.mark(how)
    chat_store.record_exchange(session, str(uuid4()), question, {"answer": answer})
    google_data.end(token)


# --- which models ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("base, held", [
    (GEMINI, True), (OPENROUTER, True), ("https://api.deepseek.com", True), ("https://eu.openrouter.ai/api/v1", True), (OTHER, False),
    ("https://openrouter.ai.example.com/v1", False), ("https://notopenrouter.ai/v1", False)])
def test_gemini_deepseek_and_openrouter_are_held_back_by_their_address(on, base, held):
    item = use(base)
    assert google_rule.may_train(item) is held
    assert (google_rule.blocked() == item) is held


def test_one_of_the_turns_two_models_is_enough(on):
    use(OTHER)
    free = model_router.add_model("llm", "Gemini", "g", GEMINI, "k")
    assert google_rule.blocked() is None
    model_router.set_tasks({"answer": free.id})
    assert google_rule.blocked().id == free.id


def test_the_conversations_own_model_counts(on):
    use(OTHER)
    free = model_router.add_model("llm", "Gemini", "g", GEMINI, "k")
    token = model_router.session_choice.set({"model": free.id})
    try:
        assert google_rule.blocked().id == free.id
    finally:
        model_router.session_choice.reset(token)


def test_a_developers_own_endpoints_are_not_held_back(on, monkeypatch):
    use(GEMINI)
    monkeypatch.setattr(model_router, "dev_env_mode", lambda: True)
    assert google_rule.blocked() is None


def test_the_students_word_holds_until_the_key_or_the_address_changes(on):
    item = use(GEMINI, google_calendar=True)
    assert google_rule.blocked() is None
    model_router.update_model(item.id, {"name": "Tên mới", "base_url": GEMINI, "enabled": True})  # «Sửa» sends the address too
    assert google_rule.blocked() is None
    for change in ({"api_key": "sk-other-9999"}, {"clear_key": True}, {"changes": {"base_url": OPENROUTER}}):
        model_router.update_model(item.id, {"base_url": GEMINI, "options": {"google_calendar": True, "max_tokens": 900}})
        assert google_rule.blocked() is None
        model_router.update_model(item.id, **{"changes": {}, **change})
        assert google_rule.blocked() is not None, change
        assert model_router.models()[-1].options == {"max_tokens": 900}


def test_connecting_a_preset_again_asks_again(on):
    preset = next(item for item in presets.PRESETS if "generativelanguage" in item.base_url)
    first = presets._keep(preset, "m", "sk-1")
    model_router.update_model(first.id, {"options": {**first.options, "google_calendar": True}})
    assert google_rule.blocked() is None
    again = presets._keep(preset, "m", "sk-2")
    assert again.id == first.id and google_rule.blocked() is not None


def test_the_settings_page_is_told_which_models_ask(on):
    item = use(GEMINI)
    other = model_router.add_model("llm", "Khác", "o", OTHER, "k")
    with TestClient(app) as client:
        url = f"/v1/models/items/{item.id}"
        done = client.post(url, json={"options": {"google_calendar": True}}, headers={"Origin": "http://127.0.0.1:8000"})
        assert done.status_code == 200, done.text
        found = {entry["id"]: entry for entry in client.get("/v1/models/settings").json()["models"]}
    assert found[item.id]["may_train"] and found[item.id]["options"]["google_calendar"] is True
    assert not found[other.id]["may_train"]


# --- the calendar's tools -------------------------------------------------------------------------------------------

def _context() -> ToolContext:
    return ToolContext(now=datetime(2026, 12, 20, 8, tzinfo=LOCAL_TZ), scratch={})


@pytest.mark.parametrize("scope", ["local", "all"])
def test_the_tools_do_not_read_google_for_a_held_back_model(on, google, turn, scope):
    use(GEMINI)
    read = agent_tools.read_schedule(agent_tools.DateRange(from_day=DAY, to_day=DAY, scope=scope), _context())
    context_ = _context()
    free = agent_tools.find_free_slots(agent_tools.FreeSlots(from_day=DAY, to_day=DAY, scope=scope, duration_minutes=60), context_)
    assert google == [] and google_data.kind() is None
    assert read["events"] == [] and SECRET not in json.dumps([read, free], ensure_ascii=False, default=str)
    for result in (read, free):  # the model is told, so it does not say the calendar is empty
        assert "Chưa đọc lịch Google" in result["coverage"] and google_data.RESULT_KEY not in result
    assert context_.scratch["slot_scope"] == "local"  # the draft's own check stays off Google too


@pytest.mark.parametrize("base, options", [(OTHER, {}), (GEMINI, {"google_calendar": True})])
def test_the_tools_read_google_for_other_models_as_before(on, google, turn, base, options):
    use(base, **options)
    read = agent_tools.read_schedule(agent_tools.DateRange(from_day=DAY, to_day=DAY), _context())
    assert len(google) == 1 and SECRET in json.dumps(read, ensure_ascii=False, default=str)
    assert read[google_data.RESULT_KEY] is True and "Chưa đọc lịch Google" not in read["coverage"]
    assert google_data.kind() == "read"


def test_without_google_connected_nothing_is_said(on, google):
    use(GEMINI)
    google_calendar.TOKEN_FILE.unlink()
    read = agent_tools.read_schedule(agent_tools.DateRange(from_day=DAY, to_day=DAY), _context())
    assert "Chưa đọc lịch Google" not in read["coverage"]


# --- the same conversation with another model -----------------------------------------------------------------------

def test_a_marked_answer_is_hidden_from_a_held_back_model_only(on, turn):
    session = str(uuid4())
    exchange(session, "mai mình có gì", f"Mai bạn có {SECRET}", "read")
    exchange(session, "cảm ơn", "Không có gì")
    use(GEMINI)
    text = json.dumps(context.conversation(session), ensure_ascii=False)
    assert SECRET not in text and google_rule.HIDDEN in text and "mai mình có gì" in text and "Không có gì" in text
    assert google_data.kind() is None
    use(OTHER)
    assert SECRET in json.dumps(context.conversation(session), ensure_ascii=False)
    assert google_data.kind() == "earlier"  # its answer may repeat it, so it is marked too


def test_a_summary_over_a_marked_answer_is_hidden_and_not_written_by_a_held_back_model(on, monkeypatch):
    session = str(uuid4())
    exchange(session, "mai mình có gì", f"Mai bạn có {SECRET}", "read")
    for number in range(20):
        exchange(session, f"câu {number}", f"trả lời {number}")
    monkeypatch.setattr(context.llm, "make_client", lambda *_, **__: pytest.fail("the model was called"), raising=False)
    use(GEMINI)
    assert context.compact(session) is False and chat_store.summary(session) is None
    last = chat_store.messages_since(session, 0)[9][0]
    chat_store.put_summary(session, last, f"Đã nói về {SECRET}")
    assert context.conversation(session)["summary"] is None
    use(OTHER)
    assert SECRET in context.conversation(session)["summary"]


def test_searching_old_conversations_hides_marked_answers(on, turn):
    session = str(uuid4())
    exchange(session, "mai mình có gì", f"Mai bạn có {SECRET}", "read")
    search = memory_tool.SessionSearchArguments(query="Khám răng phố Huế")
    whole = memory_tool.SessionSearchArguments(session_id=session)
    use(GEMINI)
    assert SECRET not in json.dumps([memory_tool.run_search(search), memory_tool.run_search(whole)], ensure_ascii=False)
    use(OTHER)
    assert SECRET in json.dumps(memory_tool.run_search(search), ensure_ascii=False)
    assert SECRET in json.dumps(memory_tool.run_search(whole), ensure_ascii=False)


def test_a_run_going_on_with_a_held_back_model_starts_again_before_its_google_read(on, turn):
    local = {"tool": "read_schedule", "arguments": {}, "result": {"events": [], "coverage": "trên máy"}}
    read = {"tool": "read_schedule", "arguments": {"scope": "all"}, "result": {"events": [EVENT], google_data.RESULT_KEY: True}}
    later = {"tool": "use_skill", "arguments": {}, "result": {"text": SECRET}}
    reads = [local, read]
    use(GEMINI)
    work = {"trace": [local, read, later]}
    assert google_rule.check_run(work, reads) == [local]
    assert SECRET not in json.dumps(work) and work["trace"][0] == local and work["trace"][1]["error"] == google_rule.HIDDEN
    use(OTHER)
    work = {"trace": [local, read, later]}
    assert google_rule.check_run(work, reads) == reads and len(work["trace"]) == 3 and google_data.kind() == "earlier"


def test_the_short_history_is_no_way_around(on):
    use(GEMINI)
    state = {"history": [{"role": "assistant", "text": SECRET}]}
    now = datetime(2026, 12, 20, 8, tzinfo=LOCAL_TZ)
    assert agent_runtime._turn_data(state, now)["recent"] == []
    use(OTHER)
    assert agent_runtime._turn_data(state, now)["recent"] == state["history"]


# --- the memory, which every later model reads -----------------------------------------------------------------------

def test_the_memory_makes_no_note_of_google_whatever_model_reviews(on, monkeypatch):
    session = str(uuid4())
    exchange(session, "mai mình có gì", f"Mai bạn có {SECRET}", "read")
    exchange(session, "mình học K68", "Đã rõ")
    use(OTHER)
    rows = google_rule.for_notes(session, chat_store.messages_since(session, 0))
    assert SECRET not in str(rows) and "mình học K68" in str(rows)
    seen = []
    monkeypatch.setattr(review, "due", lambda rows: True)
    monkeypatch.setattr(review, "_review_rows", lambda rows: seen.append(rows) or {})
    review.review(session)
    assert seen and SECRET not in str(seen)


def test_the_agents_own_note_waits_for_the_student_after_a_google_read(on, turn):
    note = memory_tool.MemoryArguments(target="user", operations=[{"action": "add", "content": "Thứ hai đi khám răng"}])
    google_data.mark()
    assert memory_tool.run_memory(note)["held"] and store.entries("user") == []


# --- a whole turn ---------------------------------------------------------------------------------------------------

def _ask(client, session, question):
    return client.post("/v1/chat", json={"question": question, "session_id": session, "request_id": str(uuid4())}).json()


def test_a_chat_that_changes_model_does_not_pass_the_calendar_on(on, google, monkeypatch):
    """Through /v1/chat: the first model reads Google; Gemini then goes on in the same chat and is sent none of it."""
    decisions, sent = [], []

    def decide(context_data, timeout):
        sent.append(json.dumps(context_data, ensure_ascii=False, default=str))
        return decisions.pop(0)

    def compose(*args, **kwargs):
        sent.append(json.dumps([args, kwargs], ensure_ascii=False, default=str))
        return reply(answers.pop(0), "done")
    monkeypatch.setattr(agent_runtime, "decide", decide)
    monkeypatch.setattr(agent_runtime.run_end.agent_answer, "compose", compose)
    monkeypatch.setattr(review, "after_turn", lambda session: None)
    session = str(uuid4())
    read = agent_runtime.Decision(tool="read_schedule", arguments={"from_day": str(DAY), "to_day": str(DAY)})
    finish = agent_runtime.Decision(tool="finish")
    use(OTHER)
    with TestClient(app) as client:
        decisions[:], answers = [read, finish], [f"Hôm đó bạn có {SECRET}"]
        assert SECRET in _ask(client, session, "xem giúp mình ngày 21/12 có việc gì không")["answer"]
        assert len(google) == 1 and SECRET in "".join(sent)
        assert set(chat_store.google_messages(session).values()) == {"read"}
        sent.clear()
        use(GEMINI)
        decisions[:], answers = [read, finish], ["Mình chưa đọc được lịch Google"]
        assert "chưa đọc" in _ask(client, session, "thế còn việc gì khác trong ngày đó không")["answer"]
    assert sent and SECRET not in "".join(sent) and len(google) == 1
    assert "Chưa đọc lịch Google" in "".join(sent)


def test_the_nightly_sweep_leaves_out_a_summary_of_a_google_read(on):
    google_session, plain = str(uuid4()), str(uuid4())
    exchange(google_session, "mai mình có gì", f"Mai bạn có {SECRET}", "read")
    exchange(plain, "mình học K68", "Đã rõ")
    for session in (google_session, plain):
        chat_store.put_summary(session, chat_store.messages_since(session, 0)[-1][0], f"Tóm tắt có {SECRET}")
    found = dreaming.light([(1, google_session, "user", "mai mình có gì"), (2, plain, "user", "mình học K68")])["sessions"]
    assert "summary" not in found[0] and SECRET in found[1]["summary"]
