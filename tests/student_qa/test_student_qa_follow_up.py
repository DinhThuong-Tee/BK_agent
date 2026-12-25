"""Follow-up regulation questions reuse the previous topic (app/core/chat/follow_up.py)."""
from unittest.mock import patch
from uuid import uuid4

import pytest

from app import chat_store
from app.core.agent import runtime as agent_runtime
from app.core.chat import api as chat_api
from app.core.tasks.helpers import reply
from app.schemas import ChatRequest, RetrievalMode
from app.core.chat import follow_up
from app.skill_runtime.student_qa import agent_tools as student_tools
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


@pytest.mark.parametrize("question, nothing", [
    ("Còn K67 thì sao?", True), ("còn k66 thi sao", True), ("Vậy khóa 65 thì thế nào ạ?", True),
    ("Trường hợp đó thì sao?", True), ("Còn học phí K66 thì sao?", False), ("Thế nộp ở đâu?", False),
    ("Vậy hệ kỹ sư thì thế nào?", False), ("Nó có mất phí không?", False)])
def test_a_follow_up_without_words_of_its_own(question, nothing):
    assert follow_up.is_follow_up(question) and follow_up.names_nothing(question) is nothing


def test_previous_for_needs_a_stored_topic():
    assert follow_up.previous_for("Còn K67 thì sao?", None) is None
    assert follow_up.previous_for("Còn K67 thì sao?", "  ") is None
    assert follow_up.previous_for("Học phí K68 bao nhiêu?", "Chuẩn ngoại ngữ K68") is None
    assert follow_up.previous_for("Còn K67 thì sao?", "Chuẩn ngoại ngữ K68") == "Chuẩn ngoại ngữ K68"


def asked_in_one_chat(tmp_path, questions, query=lambda goal: goal):
    """(what each answer was written for, [(query, mode) searched]) of ``questions``; ``query``: the model's own."""
    session = uuid4()
    calls, searches = [], []

    def answer_searched(question, searched_result, previous=None, attachment=None):
        calls.append((question, previous))
        result = reply("nguồn")
        result.retrieval.linear = True
        return result

    def decide(context, timeout):
        if context["observations"]:
            return agent_runtime.Decision(tool="finish", arguments={})
        return agent_runtime.Decision(tool="search_regulations", arguments={"query": query(context["goal"])})

    with patch.object(chat_store, "DB_PATH", tmp_path / "chat.db"), \
         patch.object(chat_store, "postgres_url", return_value=""), \
         patch.object(chat_api, "require_local_json"), \
         patch.object(chat_api.project_store, "project_for_session", return_value=None), \
         patch.object(agent_runtime, "decide", side_effect=decide), \
         patch.object(service, "search", lambda text, mode=None: searches.append((text, mode)) or searched()), \
         patch.object(service, "answer_searched", side_effect=answer_searched):
        for question in questions:
            chat_api.chat(ChatRequest(question=question, session_id=session, request_id=uuid4()), None)
    return calls, searches


TOPIC = "Chuẩn ngoại ngữ K68 là gì?"


def test_the_agent_answers_a_chain_of_follow_ups_in_the_frame_of_its_first_question(tmp_path):
    calls, searches = asked_in_one_chat(tmp_path, [TOPIC, "Còn K67 thì sao?", "Còn K66 thì sao?", "Cảm ơn bạn",
                                                   "Còn K65 thì sao?", "Học phí bao nhiêu?", "Còn K64 thì sao?"])
    assert calls == [
        (TOPIC, None),
        ("Còn K67 thì sao?", TOPIC),
        ("Còn K66 thì sao?", TOPIC),
        ("Còn K65 thì sao?", TOPIC),
        ("Học phí bao nhiêu?", None),
        ("Còn K64 thì sao?", "Học phí bao nhiêu?"),
    ]
    # The search holds the topic too, and never pays for GraphRAG.
    for text in (f"{TOPIC} Còn K67 thì sao?", f"{TOPIC} Còn K66 thì sao?", f"{TOPIC} Còn K65 thì sao?",
                 "Học phí bao nhiêu? Còn K64 thì sao?"):
        assert (text, RetrievalMode.LINEAR) in searches
    assert not any(text.startswith(TOPIC) and "Học phí" in text for text, _ in searches)


def test_a_follow_up_with_its_own_topic_keeps_what_it_found(monkeypatch):
    asked = []

    def search(text, mode):
        asked.append((text, mode))
        found = searched()
        found.context = f"[Nguồn: {len(asked)}.md | Điều 1]\n{text}"
        return found

    def answer_for(question):
        asked.clear()
        seen = []
        monkeypatch.setattr(service, "answer_searched", lambda goal, found, previous=None, attachment=None: seen.append(
            found.context) or reply("nguồn"))
        student_tools.answer_many(question, [{"query": question}], previous=TOPIC)
        return seen[0]

    monkeypatch.setattr(service, "search", search)
    monkeypatch.setattr(student_tools, "recent_search", lambda query: None)
    context = answer_for("Còn học phí K66 thì sao?")
    assert context.index(f"{TOPIC} Còn học phí K66 thì sao?") < context.index("]\nCòn học phí K66 thì sao?")
    assert "]\nCòn K66 thì sao?" not in answer_for("Còn K66 thì sao?") and len(asked) == 1


def test_the_answer_follows_the_chain_to_the_new_topic(tmp_path):
    full = {"Còn học phí K66 thì sao?": "Học phí khóa K66 là bao nhiêu?", "Còn K65 thì sao?": "Học phí khóa K65 là bao nhiêu?",
            "Thế nộp ở đâu?": "Nộp học phí ở đâu?"}
    calls, searches = asked_in_one_chat(tmp_path, [TOPIC, "Còn học phí K66 thì sao?", "Còn K65 thì sao?",
                                                   "Thế nộp ở đâu?", "Còn K64 thì sao?"],
                                        query=lambda goal: full.get(goal, goal))
    assert calls[2:] == [("Còn K65 thì sao?", "Học phí khóa K66 là bao nhiêu?"),
                         ("Thế nộp ở đâu?", "Học phí khóa K66 là bao nhiêu?"),
                         ("Còn K64 thì sao?", "Nộp học phí ở đâu?")]
    assert ("Nộp học phí ở đâu? Còn K64 thì sao?", RetrievalMode.LINEAR) in searches  # searched as typed: framed by it


def test_a_query_the_model_wrote_in_full_is_not_searched_again(tmp_path):
    full = "Chuẩn ngoại ngữ K67 là gì?"
    calls, searches = asked_in_one_chat(tmp_path, [TOPIC, "Còn K67 thì sao?"],
                                        query=lambda goal: full if goal.startswith("Còn") else goal)
    assert calls[-1] == ("Còn K67 thì sao?", TOPIC)
    assert [text for text, _ in searches] == [TOPIC, full]
