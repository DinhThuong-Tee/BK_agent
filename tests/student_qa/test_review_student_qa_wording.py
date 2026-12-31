"""Skills review 2026-11-25 (docs/lich_su/REVIEW-SKILLS.md #7, #8, #30, #33): public names survive the personal-data filter,
standalone questions are not follow-ups, internal file names never reach the student, and the default path logs a
trace without the student's words."""
import logging
from pathlib import Path

import pytest

from app.core.chat import follow_up
from app.core.pii import redact_user_text
from app.schemas import RetrievalMode
from app.skill_runtime.student_qa.links import public_wording
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever


@pytest.fixture
def corpus(tmp_path: Path) -> LinearGraphRetriever:
    (tmp_path / "kb_01_hoc_bong__qd1-2026_01.md").write_text(
        "# Điều 3. Học bổng Trần Đại Nghĩa\n\nHọc bổng Trần Đại Nghĩa dành cho sinh viên chương trình tài năng. "
        "Thư viện Tạ Quang Bửu mở cửa từ 7 giờ.\n", encoding="utf-8")
    return LinearGraphRetriever(tmp_path)


def test_names_the_school_uses_are_kept_and_other_names_hidden(corpus):  # #7
    question = "Bạn em là Nguyễn Văn An, học bổng Trần Đại Nghĩa và Thư viện Tạ Quang Bửu thế nào?"
    safe = redact_user_text(question, keep=corpus.public_names(question))
    assert "Trần Đại Nghĩa" in safe and "Tạ Quang Bửu" in safe
    assert "Nguyễn Văn An" not in safe
    assert "Trần Đại Nghĩa" not in redact_user_text(question)  # without keep the rule still hides every name


def test_the_service_keeps_public_names_in_the_prompt(corpus, monkeypatch):  # #7
    from app.skill_runtime.student_qa.service import StudentAdvisoryService
    service = StudentAdvisoryService.__new__(StudentAdvisoryService)
    service.linear = corpus
    service.config = type("Config", (), {"deepseek_api_key": "k", "advisory_model": "m", "advisory_fallback_models": []})()
    prompts = []
    monkeypatch.setattr(service, "_ask_model", lambda model, prompt: prompts.append(prompt) or "ok", raising=False)
    service._generate("Học bổng Trần Đại Nghĩa xét thế nào? (2) học bổng Trần Đại Nghĩa", "NGỮ CẢNH")
    assert "Trần Đại Nghĩa" in prompts[0] and "[tên đã che]" not in prompts[0]


@pytest.mark.parametrize("question", [
    "Thế nào là cảnh báo học tập?", "Thế nào là học phần tiên quyết?",
    "Còn bao nhiêu ngày nữa thì hết hạn đóng học phí?", "con may ngay nua thi het han",
    "Học phí học lại thì bao nhiêu?", "Nếu bị buộc thôi học thì sao?"])
def test_standalone_questions_are_not_follow_ups(question):  # #8
    assert not follow_up.is_follow_up(question)


@pytest.mark.parametrize("question", ["Còn K67 thì sao?", "Thế nộp ở đâu?", "Vậy hệ kỹ sư thì thế nào?", "K66 thì sao?"])
def test_real_follow_ups_still_are(question):
    assert follow_up.is_follow_up(question)


def test_official_file_names_and_external_notes_are_reworded():  # #30
    text = public_wording("Theo kb_01_quy_che__qd10370-2026_01.md và nguồn THAM_KHAO_NGOAI, …")
    assert "kb_" not in text and "THAM" not in text and "NGOAI" not in text


def test_the_default_path_logs_a_trace_without_the_question(caplog):  # #33
    from types import SimpleNamespace
    from app.schemas import RetrievalStatus
    from app.skill_runtime.student_qa.service import StudentAdvisoryService
    service = StudentAdvisoryService.__new__(StudentAdvisoryService)
    service.linear = SimpleNamespace(restore_diacritics=lambda text: text)
    searched = SimpleNamespace(context="[Nguồn: a.md | Điều 1]\nA", citations=[],
                               retrieval=RetrievalStatus(linear=True, graph=False, selected_mode=RetrievalMode.LINEAR,
                                                         selection_reason=""))
    service.regulations_tool = SimpleNamespace(search=lambda request: searched)
    service._generate = lambda question, context, previous=None: ("ok", "deepseek")
    with caplog.at_level(logging.INFO, logger="app.skill_runtime.student_qa.service"):
        service.answer("Bí mật riêng của em là gì", RetrievalMode.AUTO)
    trace = [record.getMessage() for record in caplog.records if "advisory_answer" in record.getMessage()]
    assert trace and "generated_by=deepseek" in trace[0] and "Bí mật" not in trace[0]
