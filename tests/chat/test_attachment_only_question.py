"""A file sent without words asks what to do with it (skill_specs 7.8 A1).

The web client fills in a fixed question when the student sends a file alone. The server recognised a different
string than the one the client sent ("…trong ảnh." against "…trong ảnh/tệp."), so the clarification never ran
and the intent model read a question that already assumed a calendar task.
"""
import re
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app import chat_store
from app.core.tasks import task_agent as chat_tasks
from app.core.tasks import intents as task_intents
from app.core.tasks import intent_schema
from app.core.tasks.task_agent import ATTACHMENT_ONLY_CLARIFICATION, ATTACHMENT_ONLY_QUESTIONS, TaskAgent
from app.schemas import ChatRequest

COMPOSER = Path(__file__).resolve().parents[2] / "web" / "src" / "chat" / "Composer.tsx"


def test_the_client_sends_the_text_the_server_recognises():
    sent = re.search(r'export const ATTACHMENT_ONLY_QUESTION = "([^"]+)";', COMPOSER.read_text(encoding="utf-8"))
    assert sent, "Composer.tsx must define ATTACHMENT_ONLY_QUESTION"
    assert sent.group(1) == ATTACHMENT_ONLY_QUESTIONS[0]


def test_a_file_without_words_asks_what_to_do_and_does_not_call_the_model():
    session, attachment = uuid4(), uuid4()
    chat_store.put_attachment(str(session), str(attachment), "Thông báo học phí học kỳ 20261")
    with patch.object(task_intents, "extract", side_effect=AssertionError("the model must not guess")):
        for question in ATTACHMENT_ONLY_QUESTIONS:
            result = TaskAgent().handle(ChatRequest(question=question, session_id=session, request_id=uuid4(),
                                                    attachment_id=attachment))
            assert result.task_status == "needs_information"
            assert result.answer == ATTACHMENT_ONLY_CLARIFICATION
    # The file stays with the chat, so the next message ("tóm tắt giúp mình") can use it.
    assert chat_store.get_state(str(session))["attachment_id"] == str(attachment)


def test_words_sent_with_the_file_still_go_to_the_model():
    session, attachment = uuid4(), uuid4()
    chat_store.put_attachment(str(session), str(attachment), "Thứ 2 7h IT1110")
    with patch.object(task_intents, "extract", return_value=intent_schema.Intent(action="clarify", clarification="?")) as model:
        TaskAgent().handle(ChatRequest(question="Thêm vào lịch giúp mình", session_id=session, request_id=uuid4(),
                                       attachment_id=attachment))
    assert model.called


def test_the_clarification_offers_more_than_a_calendar_task():
    for task in ("tóm tắt", "lịch", "đăng ký", "hồ sơ"):
        assert task in chat_tasks.ATTACHMENT_ONLY_CLARIFICATION


def test_a_question_about_the_file_is_read_from_it():
    """T-DOC-01: "Tóm tắt giúp mình" with a file went to the model, which asked back which notice was meant."""
    from datetime import datetime
    from types import SimpleNamespace
    from unittest.mock import patch
    from zoneinfo import ZoneInfo
    from app.core.tasks import intents as task_intents
    from app.core.tasks import intent_schema
    now = datetime(2026, 11, 26, 10, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
    config = SimpleNamespace(intent_api_key="key", intent_local_fast_path=False)
    with patch.object(task_intents, "settings", config), \
         patch.object(task_intents, "semantic_extract", side_effect=AssertionError("no model call")):
        for text in ("Tóm tắt giúp mình", "Thông báo này nói hạn nộp là khi nào?"):
            assert task_intents.extract(text, {}, now, image_text="THÔNG BÁO …").action == "advisory"
    with patch.object(task_intents, "settings", config), \
         patch.object(task_intents, "semantic_extract", return_value=intent_schema.Intent(action="calendar_add")):
        # Turning the file into a draft is still the model's call.
        assert task_intents.extract("Thêm các lớp trong ảnh này vào lịch", {}, now, image_text="TKB …").action == "calendar_add"
