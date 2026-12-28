"""What code still reads from the student's own words around the agent loop: a calendar draft's weekdays and AM/PM,
a file sent without words, and two user skills in one call."""
from datetime import time
from uuid import uuid4

import pytest

from app.core.chat import api as chat_api
from app.core.chat import main_path
from app.core.skills.api import STUDENT_WORDS, ToolContext, ToolStop
from app.core.tasks.intent_schema import EventDraft
from app.schemas import ChatRequest
from app.skill_runtime.custom_skills import agent_tools as user_tools
from app.skill_runtime.personal_calendar import agent_tools as calendar_tools
from app.skill_runtime.personal_calendar import student_words


def drafted(words, **event):
    args = calendar_tools.CalendarChange(operation="add", events=[EventDraft(title="Họp", **event)])
    token = STUDENT_WORDS.set(words)
    try:
        return calendar_tools.draft_calendar_change(args).intent.events[0]
    finally:
        STUDENT_WORDS.reset(token)


@pytest.mark.parametrize("words", ["nhắc tôi 7h đi họp", "Họp lúc 7:30 mai", "nhac toi 7h di hop",
                                   "chuyển sang 7h giúp mình"])
def test_a_bare_hour_is_asked_about(words):
    with pytest.raises(ToolStop, match="buổi sáng hay buổi chiều"):
        drafted(words, start=time(7, 0))


@pytest.mark.parametrize("words, start", [
    ("nhắc tôi 7h sáng đi họp", time(7)), ("nhắc tôi 7h đi họp\ntối", time(19)), ("nhac toi 7h toi di hop", time(19)),
    ("nhắc tôi 07:00 đi họp", time(7)), ("nhắc tôi 19h đi họp", time(19)), ("họp từ 9h đến 9h30", time(9)), ("ôn 2h lúc 14h", time(14))])
def test_a_clear_hour_is_drafted(words, start):
    assert drafted(words, start=start).start == start


def test_weekly_weekdays_follow_the_students_words():
    assert drafted("Thứ 3 hằng tuần họp lúc 14h", weekdays=[2], start=time(14)).weekdays == [1]
    assert drafted("Thứ 3 hằng tuần họp lúc 14h\nđổi sang thứ 5", weekdays=[3], start=time(14)).weekdays == [3]
    assert student_words.weekdays_named("họp thứ 3 lúc 14h") is None  # not a weekly request


def test_an_mcp_draft_has_no_words_to_check():
    args = calendar_tools.CalendarChange(operation="add", events=[EventDraft(title="Họp", start=time(7))])
    assert calendar_tools.draft_calendar_change(args).intent.events[0].start == time(7)


def test_a_file_without_words_is_asked_about_and_no_model_runs(monkeypatch):
    seen = []

    class Agent:
        def handle(self, request):
            seen.append(main_path.FORCED_INTENT.get())
            return chat_api.reply("ok")

    request = ChatRequest(question="Mình gửi tệp này.", session_id=uuid4(), request_id=uuid4(), attachment_id=uuid4())
    main_path.answer(request, {}, Agent())
    assert seen[-1].action == "clarify" and "tệp này" in seen[-1].clarification
    main_path.answer(request, {"pending": {"id": "d"}}, Agent())
    assert seen[-1].action != "clarify"


def test_two_user_skills_run_in_one_call(monkeypatch):
    monkeypatch.setattr(user_tools, "enabled_skill_metadata", lambda: [{"id": "a"}, {"id": "b"}])
    ran = []
    monkeypatch.setattr(user_tools, "execute_skills",
                        lambda ids, *rest, **_: ran.append(ids) or chat_api.reply("xong"))
    user_tools.use_user_skill(user_tools.UserSkill(skill_id="a", more_skill_ids=["b", "a"]),
                              ToolContext(now=None, scratch={}, goal="làm cả hai"))
    assert ran == [["a", "b"]]
    with pytest.raises(ValueError):
        user_tools.UserSkill(skill_id="a", more_skill_ids=["x"])
