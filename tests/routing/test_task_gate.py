"""The intent-model gate (app/core/tasks/gate.py, plan item 2.3), measured on the routing evals."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest

from app import chat_store
from app.core.chat import dispatcher
from app.core.tasks import gate as task_gate
from app.core.tasks import intents as task_intents
from app.core.tasks.task_agent import agent
from app.schemas import ChatRequest
from skills import registry

ROOT = Path(__file__).resolve().parents[2]
CASES = [json.loads(line) for path in sorted((ROOT / "evals" / "routing").glob("*.jsonl"))
         for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
# What reaches the TaskAgent: the keyword routes (forms, projects, skills, connections) answer the rest first.
REACHING = [case for case in CASES if dispatcher.keyword_label(registry.keyword_routes(), case["text"]) is None]


def test_no_task_from_the_routing_evals_skips_the_intent_model():
    skipped = [case["id"] for case in REACHING if case["expect"] == "task" and task_gate.plain_question(case["text"])]
    assert skipped == []


@pytest.mark.parametrize("text", [
    "Bạn có thể tạo lịch học nhóm 9h sáng mai không?", "Mình muốn đăng ký lớp 123456 được không?",
    "Tối nay mình rảnh lúc nào?", "Bạn xóa giúp mình lịch họp chiều nay được không?",
    "Có thể nhắc mình nộp học phí vào thứ 6 không?",
    "Bạn giúp mình thêm lịch thi cuối kỳ vào Google Calendar được không?"])
def test_a_request_worded_as_a_question_goes_to_the_model(text):
    assert not task_gate.plain_question(text)


@pytest.mark.parametrize("text", ["Lịch tuần này có gì?", "Lịch hôm nay có gì không?", "Lịch tối nay có gì",
                                  "Các việc đang giữ là gì?", "Việc đang chờ chốt là gì?"])
def test_reading_own_calendar_or_held_work_goes_to_the_model(text):
    # skill_specs 7.3 CAL-14 and 7.6 WF-11: these went to student-qa when the chat held no draft.
    request = SimpleNamespace(question=text, control=None, draft_id=None, attachment_id=None)
    assert task_gate.answers_without_model(request, {}) is False


@pytest.mark.parametrize("text", ["Điều kiện xét tốt nghiệp là gì?", "Sinh viên được bảo lưu tối đa bao nhiêu kỳ",
                                  "Đăng ký học phần thế nào?", "Lịch thi tuần sau có gì?",
                                  "Lịch thi cuối kỳ học kỳ này khi nào?", "Trường có công việc cho sinh viên không?"])
def test_knowledge_questions_about_the_same_topics_still_skip_it(text):
    assert task_gate.plain_question(text)


def test_most_advisory_questions_skip_it():
    advisory = [case for case in REACHING if case["expect"] == "advisory"]
    skipped = sum(task_gate.plain_question(case["text"]) for case in advisory)
    assert skipped / len(advisory) >= 0.7, f"{skipped}/{len(advisory)}"  # 74/97 when written, 73/97 once requests worded as questions go to the model


@pytest.mark.parametrize("busy", [{"pending": {"id": "d1"}}, {"uncertain_task": {"id": "t1"}}, {"awaiting_telegram_id": True},
                                  {"attachment_id": "a1"}, {"agent_run": {"status": "needs_information"}},
                                  {"agent_run": {"status": "paused_limit"}}])
def test_work_in_progress_always_goes_to_the_model(busy):
    request = SimpleNamespace(question="Điều kiện tốt nghiệp là gì?", control=None, draft_id=None, attachment_id=None)
    assert task_gate.answers_without_model(request, {}) is True
    assert task_gate.answers_without_model(request, busy) is False


def test_follow_ups_still_get_the_models_rewrite():
    assert task_gate.plain_question("Điều kiện tốt nghiệp là gì?")
    assert not task_gate.plain_question("Còn trường hợp đó thì sao?")


def test_a_plain_question_reaches_advisory_without_a_model_call(tmp_path):
    with patch.object(chat_store, "DB_PATH", tmp_path / "chat.sqlite3"), patch.dict("os.environ", {"CHAT_DATABASE_URL": ""}), \
         patch.object(task_intents, "extract", side_effect=AssertionError("no model call")):
        result = agent.handle(ChatRequest(question="Điều kiện xét tốt nghiệp là gì?", session_id=uuid4(), request_id=uuid4()))
    assert result is None  # the chat then answers from the regulations
