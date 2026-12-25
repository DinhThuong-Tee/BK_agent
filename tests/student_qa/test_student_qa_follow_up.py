"""Follow-up regulation questions reuse the previous topic (app/core/chat/follow_up.py)."""
from unittest.mock import patch
from uuid import uuid4

import pytest

from app import chat_store
from app.core.agent import runtime as agent_runtime
from app.core.chat import api as chat_api
from app.core.tasks.helpers import reply
from app.schemas import ChatRequest
from app.core.chat import follow_up
from app.skill_runtime.student_qa.runtime_service import service
from tests.student_qa.test_retrieval_api import searched

FOLLOW_UPS = [
    "Còn K67 thì sao?",
    "còn k67 thi sao",
    "Vậy hệ kỹ sư thì thế nào?",
    "Thế nộp ở đâu?",
    "Trường hợp đó có được miễn không?",
    "Thủ tục đó nộp ở đâu?",
    "Nó có mất phí không?",
    "Nếu vậy thì em phải làm gì?",
    "Như vậy có bị cảnh báo không",
    "vay thi nop o dau",
]
NEW_QUESTIONS = [
    "Học phí K68 bao nhiêu?",
    "Thẻ sinh viên làm lại ở đâu?",            # folded "thẻ" is "the", but it is not "thế"
    "Con dấu xác nhận lấy ở phòng nào?",       # "con dấu", not "còn"
    "Nợ môn có được tốt nghiệp không?",        # folded "nợ" is "no", but it is not "nó"
    "Điều kiện tốt nghiệp là gì?",
    "thu tuc xin bao luu nop o dau",
    "Em muốn hỏi về học bổng khuyến khích học tập dành cho sinh viên năm nhất có điểm trung bình cao thì "
    "cần những điều kiện gì và nộp hồ sơ ở đâu",   # long: a new question even with "thì"
]


@pytest.mark.parametrize("question", FOLLOW_UPS)
def test_follow_up_detected(question):
    assert follow_up.is_follow_up(question)


@pytest.mark.parametrize("question", NEW_QUESTIONS)
def test_new_question_not_follow_up(question):
    assert not follow_up.is_follow_up(question)


def test_previous_for_needs_a_stored_topic():
    assert follow_up.previous_for("Còn K67 thì sao?", None) is None
    assert follow_up.previous_for("Còn K67 thì sao?", "  ") is None
    assert follow_up.previous_for("Học phí K68 bao nhiêu?", "Chuẩn ngoại ngữ K68") is None
    assert follow_up.previous_for("Còn K67 thì sao?", "Chuẩn ngoại ngữ K68") == "Chuẩn ngoại ngữ K68"


def test_the_agent_answers_a_follow_up_in_the_frame_of_the_question_before(tmp_path):
    session = uuid4()
    calls = []

    def answer_searched(question, searched_result, previous=None, attachment=None):
        calls.append((question, previous))
        result = reply("nguồn")
        result.retrieval.linear = True
        return result

    def decide(context, timeout):
        if context["observations"]:
            return agent_runtime.Decision(tool="finish", arguments={})
        return agent_runtime.Decision(tool="search_regulations", arguments={"query": context["goal"]})

    with patch.object(chat_store, "DB_PATH", tmp_path / "chat.db"), \
         patch.object(chat_store, "postgres_url", return_value=""), \
         patch.object(chat_api, "require_local_json"), \
         patch.object(chat_api.project_store, "project_for_session", return_value=None), \
         patch.object(agent_runtime, "decide", side_effect=decide), \
         patch.object(service, "search", lambda query, mode=None: searched()), \
         patch.object(service, "answer_searched", side_effect=answer_searched):
        for question in ("Chuẩn ngoại ngữ K68 là gì?", "Còn K67 thì sao?", "Học phí bao nhiêu?"):
            chat_api.chat(ChatRequest(question=question, session_id=session, request_id=uuid4()), None)
    assert calls == [
        ("Chuẩn ngoại ngữ K68 là gì?", None),
        ("Còn K67 thì sao?", "Chuẩn ngoại ngữ K68 là gì?"),
        ("Học phí bao nhiêu?", None),
    ]
