"""Keyword routes come from the skills' declarations (Phase 4c of docs/improvement_plan.md)."""
from unittest.mock import patch
from uuid import uuid4

import pytest

from app.core.chat import api as chat_api
from app.core.chat import dispatcher
from app.core.skills.api import Match, Route, Stage, Turn
from app.core.tasks.helpers import reply
from app.schemas import ChatRequest
from skills import registry


@pytest.fixture(autouse=True)
def isolated_chat_store(tmp_path, monkeypatch):
    monkeypatch.setattr(chat_api.chat_store, "DB_PATH", tmp_path / "chat.db")
    monkeypatch.setattr(chat_api.chat_store, "postgres_url", lambda: "")


def test_route_order_is_the_old_management_then_form_order():
    owners = [(route.order, route.match.__module__.removeprefix("app.skill_runtime.").removeprefix("skills.").split(".")[0])
              for route in registry.keyword_routes()]
    assert owners == [(10, "connections"), (20, "custom_skills"), (30, "study_projects"),
                      (40, "custom_skills"), (50, "student_requests"), (55, "timetable_lookup"), (60, "wayfinding")]


def test_first_match_wins_and_reports_its_label():
    routes = registry.keyword_routes()
    assert dispatcher.keyword_label(routes, "Kiểm tra kết nối Google Calendar") == "connections"
    assert dispatcher.keyword_label(routes, "Soạn đơn xin phúc tra điểm") == "form:grade_review"
    assert dispatcher.keyword_label(routes, "Học phí bao nhiêu?") is None


def test_a_new_skill_route_needs_no_change_in_chat_api():
    """What adding a skill with a keyword route costs: a Route in its skill.py, nothing in chat_api."""
    def match(turn: Turn):
        return Match("demo-skill", "demo") if "demo" in turn.question else None

    demo = Route(Stage.KEYWORD, 5, match, lambda turn, found: reply("Demo trả lời", "done",
                                                                     [{"type": "builtin_skill", "skill_id": "demo-skill"}]))
    request = ChatRequest(question="chạy demo", session_id=uuid4(), request_id=uuid4())
    with patch.object(chat_api, "require_local_json"), \
         patch.object(chat_api.project_store, "project_for_session", return_value=None), \
         patch.object(chat_api, "keyword_routes", return_value=(demo, *registry.keyword_routes())), \
         patch.object(chat_api.agent, "handle", side_effect=AssertionError("keyword routes come first")):
        first = chat_api.chat(request, None)
        replay = chat_api.chat(request, None)
    assert first.answer == "Demo trả lời"
    assert replay.model_dump() == first.model_dump()  # the shared receipt step ran
    assert first.actions == [{"type": "builtin_skill", "skill_id": "demo-skill"}]


@pytest.mark.parametrize("text", ["Xem lịch Google ngày mai", "Hủy sự kiện họp nhóm trên Google Calendar",
                                  "Liệt kê lịch Telegram nhắc tuần này", "Kiểm tra lịch Google Calendar tuần sau"])
def test_calendar_work_naming_a_service_is_not_the_connections_card(text):
    assert dispatcher.keyword_label(registry.keyword_routes(), text) is None  # it reaches the TaskAgent


@pytest.mark.parametrize("text", ["Kiểm tra kết nối Google Calendar", "Xem trạng thái Google Calendar",
                                  "ngắt kết nối telegram giúp mình"])
def test_questions_about_the_link_itself_still_open_it(text):
    assert dispatcher.keyword_label(registry.keyword_routes(), text) == "connections"
