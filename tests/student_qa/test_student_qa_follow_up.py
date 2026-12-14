"""Follow-up regulation questions reuse the previous topic (app/core/chat/follow_up.py)."""
from unittest.mock import patch
from uuid import uuid4

import pytest

from app import chat_store
from app.core.chat import api as chat_api
from app.core.tasks.helpers import reply
from app.schemas import ChatRequest
from app.core.chat import follow_up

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


def test_chat_passes_previous_topic_and_keeps_it_anchored(tmp_path):
    session = uuid4()
    result = reply("nguồn")
    result.retrieval.linear = True
    calls = []

    def answer(question, mode, previous=None):
        calls.append((question, previous))
        return result.model_copy(deep=True)

    with patch.object(chat_store, "DB_PATH", tmp_path / "chat.db"), \
         patch.object(chat_store, "postgres_url", return_value=""), \
         patch.object(chat_api, "require_local_json"), \
         patch.object(chat_api.project_store, "project_for_session", return_value=None), \
         patch.object(chat_api.agent, "handle", return_value=None), \
         patch.object(chat_api, "keyword_routes", return_value=()), \
         patch.object(chat_api.student_requests, "requested_template", return_value=None), \
         patch.object(chat_api, "select_skills", return_value=([], "test")), \
         patch.object(chat_api.service, "answer", side_effect=answer):
        for question in ("Chuẩn ngoại ngữ K68 là gì?", "Còn K67 thì sao?", "Còn K66 thì sao?",
                         "Học phí bao nhiêu?"):
            chat_api.chat(ChatRequest(question=question, session_id=session, request_id=uuid4()), None)
    assert calls == [
        ("Chuẩn ngoại ngữ K68 là gì?", None),
        ("Còn K67 thì sao?", "Chuẩn ngoại ngữ K68 là gì?"),
        ("Còn K66 thì sao?", "Chuẩn ngoại ngữ K68 là gì?"),   # anchored, not chained
        ("Học phí bao nhiêu?", None),
    ]
