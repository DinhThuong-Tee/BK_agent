"""The agent loop as the chat's main path (AGENT_MAIN_PATH; app/core/chat/main_path.py; plan 5e).

With the flag on, a message past the shortcuts goes to the agent loop: no keyword route, no intent model, no
user-skill selector. The one fixed command (/hoi), a typed "chốt"/"hủy" for a waiting draft and "tiếp tục" are still code.
"""
from __future__ import annotations

import dataclasses
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import chat_store
from app.core.agent import runtime as agent_runtime
from app.core.agent import tools as agent_tools
from app.core.chat import api as chat_api
from app.core.chat import main_path
from app.core.tasks import intents as task_intents
from app.core.tasks.helpers import reply
from app.main import app
from app.skill_runtime.custom_skills import agent_tools as user_skill_tools
from app.skill_runtime.student_qa import service as service_module
from app.skill_runtime.student_qa.retrieval import api as retrieval_api
from app.skill_runtime.student_qa.runtime_service import service
from tests.student_qa.test_retrieval_api import searched


class Decisions:
    """The agent model's decisions, in order; records the context of each step."""

    def __init__(self, *steps):
        self.steps, self.contexts = list(steps), []

    def __call__(self, context, timeout):
        self.contexts.append(context)
        tool, arguments, *extra = self.steps.pop(0)
        return agent_runtime.Decision(tool=tool, arguments=arguments, **(extra[0] if extra else {}))


@pytest.fixture
def client():
    with TestClient(app) as http, \
         patch.object(task_intents, "extract", side_effect=AssertionError("the main path never asks the intent model")), \
         patch.object(chat_api, "select_skills", side_effect=AssertionError("the main path never picks a user skill")):
        yield http


@pytest.fixture
def flag(monkeypatch):
    monkeypatch.setattr(agent_tools, "settings", dataclasses.replace(agent_tools.settings, agent_main_path=True))
    retrieval_api._recent.clear()


def ask(client, text, session, **extra):
    response = client.post("/v1/chat", json={"question": text, "session_id": session, "request_id": str(uuid4()), **extra})
    assert response.status_code == 200, response.text
    return response.json()


def regulations(monkeypatch):
    monkeypatch.setattr(service, "search", lambda query, mode=None: searched())
    monkeypatch.setattr(service_module.StudentAdvisoryService, "_generate",
                        lambda self, question, context, *args, **kwargs: ("Học lại theo Điều 10.", "deepseek"))


def test_a_regulations_question_is_the_agents(client, flag, monkeypatch):
    regulations(monkeypatch)
    decide = Decisions(("search_regulations", {"query": "học lại"}), ("finish", {}))
    monkeypatch.setattr(agent_runtime, "decide", decide)
    result = ask(client, "Quy định học lại thế nào?", str(uuid4()))
    assert result["answer"] == "Học lại theo Điều 10." and result["citations"]
    assert {"type": "builtin_skill", "skill_id": "student-qa"} in result["actions"]
    assert decide.contexts[0]["goal"] == "Quy định học lại thế nào?"


def test_a_keyword_message_goes_to_the_agent_not_the_route(client, flag, monkeypatch):
    decide = Decisions(("open_request_form", {"template_id": "leave"}))
    monkeypatch.setattr(agent_runtime, "decide", decide)
    result = ask(client, "Soạn giúp mình đơn xin bảo lưu", str(uuid4()))
    assert {"type": "student_request_form", "template_id": "leave"} in result["actions"]
    assert decide.contexts  # the model chose the form; the keyword route did not


def test_flag_off_keeps_the_old_chain(client, monkeypatch):
    monkeypatch.setattr(agent_runtime, "decide", Decisions())  # any call fails: no steps
    result = ask(client, "Soạn giúp mình đơn xin bảo lưu", str(uuid4()))
    assert any(action["type"] == "student_request_form" for action in result["actions"])


@pytest.mark.parametrize("ids", [{}, {"session_id": "00000000-0000-4000-8000-000000000001"}])
def test_without_a_turn_a_message_is_a_regulations_question(client, flag, monkeypatch, ids):
    """No session or no request id (API, eval scripts): the regulations answer with its sources, in code; no keyword
    route, intent model or agent loop (owner, 2026-12-16, goal 4 Q1)."""
    regulations(monkeypatch)
    monkeypatch.setattr(agent_runtime, "decide", Decisions())  # any agent decision fails
    monkeypatch.setattr(chat_api, "keyword_routes", lambda: (_ for _ in ()).throw(AssertionError("keyword route")))
    response = client.post("/v1/chat", json={"question": "Quy định học lại thế nào?", **ids})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["answer"] == "Học lại theo Điều 10." and result["citations"]
    assert {"type": "builtin_skill", "skill_id": "student-qa"} in result["actions"]


def test_without_a_turn_a_task_finds_no_source(client, flag, monkeypatch):
    """«Soạn đơn» without a session is no form card any more: with nothing cited it is the 404 of any question."""
    monkeypatch.setattr(service, "answer", lambda *args, **kwargs: reply("Không có căn cứ.", "done"))  # nothing cited
    monkeypatch.setattr(agent_runtime, "decide", Decisions())
    response = client.post("/v1/chat", json={"question": "Soạn giúp mình đơn xin bảo lưu"})
    assert response.status_code == 404


def drafted(client, session, monkeypatch):
    """A calendar draft made by the agent loop (/lich is gone, owner 2026-12-11), waiting for Xác nhận."""
    event = {"title": "Họp nhóm", "day": "2099-12-09", "start": "14:30", "end": "15:30"}
    monkeypatch.setattr(agent_runtime, "decide", Decisions(("draft_calendar_change", {"operation": "add", "events": [event]})))
    result = ask(client, "Thêm lịch họp nhóm ngày 9/12/2099 lúc 14h30", session)
    assert result["task_status"] == "awaiting_confirmation"
    return chat_store.get_state(session)["pending"]


def test_a_question_in_between_keeps_the_waiting_draft(client, flag, monkeypatch):
    session = str(uuid4())
    pending = drafted(client, session, monkeypatch)
    regulations(monkeypatch)
    monkeypatch.setattr(agent_runtime, "decide", Decisions(("search_regulations", {"query": "học lại"}), ("finish", {})))
    result = ask(client, "Quy định học lại thế nào?", session)
    assert result["answer"].startswith("Học lại theo Điều 10.") and result["answer"].endswith(main_path.PENDING_REMINDER)
    assert {"type": "pending_draft", "draft_id": pending["id"], "expires_at": pending["expires_at"]} in result["actions"]
    assert chat_store.get_state(session)["pending"]["id"] == pending["id"]  # not held away, not dropped


def test_a_typed_cancel_is_code(client, flag, monkeypatch):
    session = str(uuid4())
    pending = drafted(client, session, monkeypatch)
    monkeypatch.setattr(agent_runtime, "decide", Decisions())
    result = ask(client, "hủy", session, draft_id=pending["id"])
    assert result["answer"].startswith("Đã hủy bản nháp") and chat_store.get_state(session)["pending"] is None


def test_the_answer_to_the_agents_question_continues_its_run(client, flag, monkeypatch):
    session = str(uuid4())
    monkeypatch.setattr(agent_runtime, "decide", Decisions(("ask", {"question": "Bạn muốn học vào buổi nào?"})))
    asked = ask(client, "Tìm giúp mình giờ trống để ôn thi", session)
    assert asked["task_status"] == "needs_information"
    run_id = chat_store.get_state(session)["agent_run"]["id"]
    decide = Decisions(("ask", {"question": "Ngày nào?"}))
    monkeypatch.setattr(agent_runtime, "decide", decide)
    ask(client, "Buổi tối", session)
    run = chat_store.get_state(session)["agent_run"]
    assert run["id"] == run_id and run["followup"] == "Buổi tối"
    assert decide.contexts[0]["goal"] == "Tìm giúp mình giờ trống để ôn thi"


def test_turn_intent_rules():
    waiting = {"pending": {"id": "d1"}, "agent_run": {"status": "drafted", "pending_id": "d1"}}
    assert main_path.turn_intent("tiếp tục", {}).action == "resume"
    assert main_path.turn_intent("chốt", waiting).action == "confirm"
    assert main_path.turn_intent("chốt", {}).action == "agent_run"  # nothing waits: the model reads it
    assert main_path.turn_intent("thêm 1 buổi nữa", waiting).continuation is True
    assert main_path.turn_intent("ok", {"agent_run": {"status": "needs_information"}}).continuation is True
    assert main_path.turn_intent("Quy định học lại?", {"agent_run": {"status": "completed"}}).continuation is None


def test_every_chat_state_with_a_session_takes_the_main_path(flag):
    """A waiting Telegram ID and an uncertain task no longer send the chat to the old chain (goal 4, R1)."""
    request = type("Request", (), {"session_id": "s", "request_id": "r"})()
    for state in ({}, {"awaiting_telegram_id": True, "calendar_saved_waiting_telegram": True},
                  {"uncertain_task": {"id": "u1"}}):
        assert main_path.takes(request, state)
    assert not main_path.takes(type("Request", (), {"session_id": None, "request_id": "r"})(), {})


def test_the_old_chain_states_are_read_in_code():
    waiting_id = {"awaiting_telegram_id": True}
    for text, number in (("123456789", 123456789), ("ID: 1234", 1234), ("telegram id là 98765", 98765)):
        intent = main_path.turn_intent(text, waiting_id)
        assert (intent.action, intent.telegram_user_id) == ("telegram_pair", number)
    assert main_path.turn_intent("2", waiting_id).action == "agent_run"  # an item of a list, not an ID
    assert main_path.turn_intent("123456789", {}).action == "agent_run"  # no ID is awaited
    uncertain = {"uncertain_task": {"id": "u1"}}
    assert main_path.turn_intent("hủy", uncertain).action == "cancel"
    assert main_path.turn_intent("chốt", uncertain).action == "confirm"
    assert main_path.turn_intent("tiếp tục", uncertain).action == "resume"
    assert main_path.turn_intent("dung", uncertain).action == "clarify"
    asking = {**uncertain, "agent_run": {"status": "needs_information"}}
    assert main_path.turn_intent("hủy", asking).action == "cancel"  # ends the wait even while the run asks
    assert main_path.turn_intent("ok", asking).continuation is True  # "ok" answers the run's question
    assert main_path.turn_intent("Lịch tuần này có gì?", uncertain).action == "agent_run"


def test_a_typed_telegram_id_pairs_without_a_model(client, flag, monkeypatch):
    from app.skill_runtime.personal_calendar import telegram_routes
    session = str(uuid4())
    chat_store.put_state(session, {"pending": None, "history": [], "awaiting_telegram_id": True,
                                   "calendar_saved_waiting_telegram": True})
    paired = []
    monkeypatch.setattr(telegram_routes, "pair_user", lambda user: paired.append(user) or {"connected": True})
    monkeypatch.setattr(agent_runtime, "decide", Decisions())  # any model call fails
    result = ask(client, "ID: 123456", session)
    assert paired == [123456] and result["answer"].startswith("Đã kết nối Telegram. Lịch của bạn đã được lưu")
    state = chat_store.get_state(session)
    assert not state.get("awaiting_telegram_id") and not state.get("calendar_saved_waiting_telegram")


def test_another_message_while_an_id_is_awaited_goes_to_the_agent(client, flag, monkeypatch):
    session = str(uuid4())
    chat_store.put_state(session, {"pending": None, "history": [], "awaiting_telegram_id": True})
    decide = Decisions(("ask", {"question": "Bạn muốn xem lịch ngày nào?"}))
    monkeypatch.setattr(agent_runtime, "decide", decide)
    result = ask(client, "Xem lịch giúp mình", session)
    assert result["task_status"] == "needs_information" and decide.contexts
    assert chat_store.get_state(session)["awaiting_telegram_id"]  # still waiting for the ID


def test_an_uncertain_task_is_ended_or_told_in_code(client, flag, monkeypatch):
    from app.core.tasks.task_agent import UNCERTAIN_TASK
    session = str(uuid4())
    chat_store.put_state(session, {"pending": None, "history": [], "uncertain_task": {"id": "u1"}})
    monkeypatch.setattr(agent_runtime, "decide", Decisions())
    for text in ("chốt", "tiếp tục"):
        told = ask(client, text, session)
        assert (told["answer"], told["task_status"]) == (UNCERTAIN_TASK, "interrupted")
    ended = ask(client, "hủy", session)
    assert ended["answer"].startswith("Đã bỏ theo dõi thao tác chưa xác định")
    assert "uncertain_task" not in chat_store.get_state(session)


def test_a_typed_cancel_in_a_project_chat_needs_no_intent_model(client, flag, monkeypatch):
    session, project = str(uuid4()), str(uuid4())
    pending = drafted(client, session, monkeypatch)
    monkeypatch.setattr(chat_api.project_store, "bind_session", lambda project_id, session_id: None)
    monkeypatch.setattr(chat_api.project_advisor, "answer",
                        lambda project_id, question, session_id: reply("Trả lời của dự án."))
    cancelled = ask(client, "hủy", session, project_id=project, draft_id=pending["id"])
    assert cancelled["answer"].startswith("Đã hủy bản nháp") and chat_store.get_state(session)["pending"] is None
    # Nothing waits now: the same word is the project advisor's.
    assert ask(client, "ok", session, project_id=project)["answer"] == "Trả lời của dự án."


def test_a_user_skill_runs_through_execute_skills(client, flag, monkeypatch):
    monkeypatch.setattr(user_skill_tools, "enabled_skill_metadata",
                        lambda: [{"id": "study-plan", "name": "Lập kế hoạch", "description": "Lập kế hoạch học"}])
    ran = []
    monkeypatch.setattr(user_skill_tools, "execute_skills",
                        lambda ids, text, method, reason: ran.append((ids, text)) or reply("Kế hoạch 4 tuần.", "done", links=[]))
    monkeypatch.setattr(agent_runtime, "decide", Decisions(("list_user_skills", {}), ("use_user_skill", {"skill_id": "study-plan"})))
    result = ask(client, "Lập kế hoạch ôn thi 4 tuần", str(uuid4()))
    assert result["answer"] == "Kế hoạch 4 tuần." and ran == [(["study-plan"], "Lập kế hoạch ôn thi 4 tuần")]


def test_a_regulations_read_marked_last_is_answered_without_a_second_decision(client, flag, monkeypatch):
    regulations(monkeypatch)
    decide = Decisions(("search_regulations", {"query": "học lại"}, {"last": True}))  # no "finish" step follows
    monkeypatch.setattr(agent_runtime, "decide", decide)
    result = ask(client, "Quy định học lại thế nào?", str(uuid4()))
    assert result["answer"] == "Học lại theo Điều 10." and result["citations"] and len(decide.contexts) == 1


def test_the_mcp_named_regulations_read_marked_last_also_skips_the_second_decision(client, flag, monkeypatch):
    # The name the model sees on the main path (docs/mcp_server_plan.md bước 4h, tests/agent/test_agent_mcp_tools.py).
    regulations(monkeypatch)
    decide = Decisions(("mcp__documents__search_regulations", {"query": "học lại"}, {"last": True, "step": "Tra cứu"}))
    monkeypatch.setattr(agent_runtime, "decide", decide)
    result = ask(client, "Quy định học lại thế nào?", str(uuid4()))
    assert result["answer"] == "Học lại theo Điều 10." and result["citations"] and len(decide.contexts) == 1


def test_each_steps_note_reaches_the_next_steps(client, flag, monkeypatch):
    # The ReAct "thought": the model's note on why it took a step stays with that step's observation.
    regulations(monkeypatch)
    decide = Decisions(("skill_view", {"skill": "student-qa"}, {"note": "Đọc cách tra quy chế trước"}),
                       ("search_regulations", {"query": "học lại"}, {"note": "Đã đọc skill; tra quy định học lại"}),
                       ("finish", {}))
    monkeypatch.setattr(agent_runtime, "decide", decide)
    result = ask(client, "Quy định học lại thế nào?", str(uuid4()))
    assert result["answer"] == "Học lại theo Điều 10."
    assert [item.get("note") for item in decide.contexts[2]["observations"]] == [
        "Đọc cách tra quy chế trước", "Đã đọc skill; tra quy định học lại"]
    assert "Đọc cách tra quy chế" not in result["answer"]


def test_the_connections_and_projects_cards_are_the_agents(client, flag, monkeypatch):
    monkeypatch.setattr(agent_runtime, "decide", Decisions(("open_connections", {})))
    result = ask(client, "Google Calendar của mình đã kết nối chưa", str(uuid4()))
    assert {"type": "builtin_manager", "manager": "connections"} in result["actions"]
    monkeypatch.setattr(agent_runtime, "decide", Decisions(("open_projects", {})))
    result = ask(client, "Tạo dự án mới tên Đồ án tốt nghiệp", str(uuid4()))
    assert {"type": "builtin_manager", "manager": "projects"} in result["actions"]


def test_directions_run_the_command_code(client, flag, monkeypatch):
    from mcp_servers.services.wayfinding import directions
    monkeypatch.setattr(agent_runtime, "decide", Decisions(("show_directions", {"destination": "D9", "origin": "cổng Parabol"})))
    result = ask(client, "Chỉ đường cho mình đến D9 từ cổng Parabol với", str(uuid4()))
    assert result["answer"] == directions.answer("D9 từ cổng Parabol")[0]


def test_a_calendar_request_with_its_own_time_is_drafted_for_confirmation(client, flag, monkeypatch):
    session = str(uuid4())
    event = {"title": "Họp nhóm đồ án", "day": "2099-12-09", "start": "14:00", "end": "15:00"}
    monkeypatch.setattr(agent_runtime, "decide", Decisions(("draft_calendar_change", {"operation": "add", "events": [event]})))
    result = ask(client, "Thêm lịch họp nhóm đồ án ngày 9/12/2099 lúc 14h", session)
    assert result["task_status"] == "awaiting_confirmation"
    pending = chat_store.get_state(session)["pending"]
    assert pending["intent"]["action"] == "calendar_add" and pending["intent"]["events"][0]["start"].startswith("14:00")


def test_a_sentence_about_the_waiting_draft_shows_its_card_again(client, flag, monkeypatch):
    session = str(uuid4())
    pending = drafted(client, session, monkeypatch)
    monkeypatch.setattr(agent_runtime, "decide", Decisions(("show_waiting_draft", {})))
    result = ask(client, "ừ đúng rồi đó, cứ tiếp tục đi bạn", session)
    assert result["task_status"] == "awaiting_confirmation"
    waiting = chat_store.get_state(session)["pending"]
    assert waiting["id"] == pending["id"] and not waiting.get("confirmed")  # shown again, never confirmed by the run


def test_show_waiting_draft_with_nothing_waiting_goes_back_to_the_model(client, flag, monkeypatch):
    decide = Decisions(("show_waiting_draft", {}), ("ask", {"question": "Bạn muốn hủy việc nào?"}))
    monkeypatch.setattr(agent_runtime, "decide", decide)
    result = ask(client, "thôi hủy cái vừa rồi nha", str(uuid4()))
    assert result["task_status"] == "needs_information"
    assert decide.contexts[1]["observations"][-1]["error"] == "Không có bản nháp nào đang chờ."


def test_the_skills_card_is_the_agents(client, flag, monkeypatch):
    monkeypatch.setattr(agent_runtime, "decide", Decisions(("open_skills", {})))
    result = ask(client, "Upload giúp mình file skill cv_review.zip này vào app", str(uuid4()))
    assert {"type": "builtin_manager", "manager": "skills"} in result["actions"]


def test_directions_only_to_a_place_of_the_school(client, flag, monkeypatch):
    decide = Decisions(("show_directions", {"destination": "A1"}), ("ask", {"question": "A1 là khu nào?"}))
    monkeypatch.setattr(agent_runtime, "decide", decide)
    ask(client, "đi tới A1 thế nào", str(uuid4()))
    assert "không phải một tòa" in decide.contexts[1]["observations"][-1]["error"]


class CostlyDecisions(Decisions):
    """Decisions that each cost ``tokens`` (as runtime.decide counts them from the endpoint's usage)."""

    def __init__(self, tokens, *steps):
        super().__init__(*steps)
        self.tokens = tokens

    def __call__(self, context, timeout):
        decision = super().__call__(context, timeout)
        decision._tokens = self.tokens
        return decision


def test_the_turn_stops_at_its_token_cap(client, flag, monkeypatch):
    """Plan D5: the decisions of one turn may use AGENT_MAX_TOKENS; past it no further decision is asked
    for, and what was read is answered."""
    regulations(monkeypatch)
    monkeypatch.setattr(agent_runtime, "settings", dataclasses.replace(agent_runtime.settings, agent_max_tokens=10_000))
    decide = CostlyDecisions(6_000, ("search_regulations", {"query": "học lại"}),
                             ("search_regulations", {"query": "học cải thiện"}), ("finish", {}))
    monkeypatch.setattr(agent_runtime, "decide", decide)
    session = str(uuid4())
    result = ask(client, "Quy định học lại và học cải thiện thế nào?", session)
    assert result["answer"].startswith("Học lại theo Điều 10.") and "đã hết 10.000 token" in result["answer"]
    assert result["citations"] and result["task_status"] == "partial" and len(decide.contexts) == 2
    run = chat_store.get_state(session)["agent_run"]
    assert run["status"] == "paused_limit" and run["tokens"] == 12_000


def test_the_token_cap_with_nothing_read_says_so(client, flag, monkeypatch):
    monkeypatch.setattr(agent_runtime, "settings", dataclasses.replace(agent_runtime.settings, agent_max_tokens=10_000))
    monkeypatch.setattr(agent_runtime, "decide", CostlyDecisions(12_000, ("search_regulations", {"wrong": "field"})))
    result = ask(client, "Quy định học lại thế nào?", str(uuid4()))
    assert result["answer"].startswith("Đã dừng vì lượt này đã dùng hết giới hạn 10.000 token")
    assert result["task_status"] == "waiting"


def test_a_turn_under_its_token_cap_answers(client, flag, monkeypatch):
    regulations(monkeypatch)
    monkeypatch.setattr(agent_runtime, "settings", dataclasses.replace(agent_runtime.settings, agent_max_tokens=10_000))
    monkeypatch.setattr(agent_runtime, "decide", CostlyDecisions(4_000, ("search_regulations", {"query": "học lại"}),
                                                                 ("finish", {})))
    session = str(uuid4())
    assert ask(client, "Quy định học lại thế nào?", session)["answer"] == "Học lại theo Điều 10."
    assert chat_store.get_state(session)["agent_run"]["tokens"] == 8_000


def decisions_from(monkeypatch, *contents):
    """The real ``runtime.decide`` on an endpoint that answers ``contents`` in turn; the requests it got."""
    from types import SimpleNamespace
    requests, left = [], iter(contents)

    def create(**request):
        requests.append(request)
        return SimpleNamespace(usage=SimpleNamespace(total_tokens=5_000), choices=[
            SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=next(left)))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(agent_runtime.llm, "make_client", lambda *args, **kwargs: client)
    return requests


def test_a_wrong_decision_json_is_sent_back_once_with_what_was_wrong(flag, monkeypatch):
    requests = decisions_from(monkeypatch, '{"tool":"finish","why":"xong"}', '{"tool":"finish"}')
    decision = agent_runtime.decide({}, 5)
    assert decision.tool == "finish" and decision._tokens == 10_000  # both calls count for the turn's cap
    assert "why" in requests[1]["messages"][-1]["content"] and requests[1]["timeout"] == 5
    assert requests[1]["messages"][:2] == requests[0]["messages"] and len(requests[0]["messages"]) == 2


def test_a_decision_json_wrong_twice_stops(flag, monkeypatch):
    requests = decisions_from(monkeypatch, "không phải JSON", "vẫn không", '{"tool":"finish"}')
    with pytest.raises(ValueError):
        agent_runtime.decide({}, 5)
    assert len(requests) == 2


def test_a_decision_counts_the_tokens_its_call_used():
    from types import SimpleNamespace

    def response(usage, content='{"tool":"finish","arguments":{}}'):
        return SimpleNamespace(usage=usage, choices=[SimpleNamespace(finish_reason="stop",
                                                                     message=SimpleNamespace(content=content))])

    assert agent_runtime.used_tokens(response(SimpleNamespace(total_tokens=9_100)), "p", "u") == 9_100
    assert agent_runtime.used_tokens(response(SimpleNamespace(total_tokens=None, prompt_tokens=900,
                                                              completion_tokens=100)), "p", "u") == 1_000
    # No usage from the endpoint: an estimate from the characters sent and received, never 0.
    assert agent_runtime.used_tokens(response(None), "x" * 3000, "y" * 3000) > 2_000
    with patch.object(task_intents, "OpenAI") as factory:
        factory.return_value.chat.completions.create.return_value = response(SimpleNamespace(total_tokens=7_777))
        assert agent_runtime.decide({}, 5)._tokens == 7_777


def test_the_token_cap_is_a_bounded_setting():
    """AGENT_MAX_TOKENS (default 100.000) is read once at import, held between 10.000 and 1.000.000."""
    from app.core.settings import settings

    assert 10_000 <= settings.agent_max_tokens <= 1_000_000


def test_a_sample_turn_calls_a_tool_of_mcp_servers_by_its_mcp_name(client, flag, monkeypatch):
    # Đợt 2 D (mcp_servers/PROGRESS.md): the 13 old servers are gone; the agent's tool still runs on the server
    # mcp_servers (in this process, tests/conftest.py) through app/core/mcp/server_link.py.
    from app.core.agent import answer as agent_answer
    from app.core.mcp import server_link
    calls, real = [], server_link.call
    monkeypatch.setattr(server_link, "call", lambda name, arguments, **kw: calls.append(name) or real(name, arguments, **kw))
    monkeypatch.setattr(agent_answer, "write", lambda goal, results, *args, **kwargs: reply("Tuần học: " + " ".join(results)[:200], "done"))
    decide = Decisions(("mcp__system__school_week", {"day": "2026-12-10"}, {"step": "Xem tuần học"}), ("finish", {}))
    monkeypatch.setattr(agent_runtime, "decide", decide)
    result = ask(client, "Ngày 10/12/2026 là tuần học thứ mấy?", str(uuid4()))
    assert calls == ["school_week"]
    assert result["answer"].startswith("Tuần học: ") and "tuần" in result["answer"].lower()[10:]
