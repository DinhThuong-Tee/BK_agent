"""A question with several meanings ("nghỉ học được không?") is answered for every meaning (ambiguity.py)."""
from unittest.mock import patch

import pytest

from app.schemas import Citation, RetrievalMode, RetrievalStatus
from app.contracts.regulations import RegulationSearchResult
from skills.student_qa.scripts import ambiguity


@pytest.mark.parametrize("question", ["nghỉ học được ko", "nghi hoc duoc ko", "Em muốn nghỉ học thì sao?"])
def test_an_unsettled_term_has_its_readings(question):
    assert [reading.label for reading in ambiguity.readings(question)] == [
        "nghỉ một hay vài buổi học (vắng mặt)", "nghỉ học tạm thời (bảo lưu)", "thôi học hẳn (tự nguyện thôi học)"]


@pytest.mark.parametrize("question", ["Nghỉ học tạm thời cần gì?", "Bảo lưu tối đa mấy kỳ?", "Nghỉ học hôm nay có bị trừ điểm không",
                                      "Thủ tục thôi học", "Điều kiện tốt nghiệp là gì?"])
def test_a_settled_or_unrelated_question_has_none(question):
    assert ambiguity.readings(question) == ()


# Every term: an unsettled question has its readings, a settled or unrelated one has none; "hoan" typed without diacritics may be "hoàn" (refund, complete).
CASES = {
    # question: expected number of readings (0 = not ambiguous)
    "nghỉ học được ko": 3, "nghi hoc duoc ko": 3, "Nghỉ học tạm thời cần gì?": 0,
    "Em xin hoãn được không?": 3, "xin hoan duoc ko": 3, "Hoãn thi cuối kỳ cần gì?": 0, "Hoàn học phí khi nào?": 0,
    "hoan thanh do an the nao": 0, "hoan tien hoc phi": 0, "Tạm hoãn nghĩa vụ quân sự thế nào?": 0,
    "Thi lại được không?": 3, "thi lai duoc ko": 3, "Trượt môn thì thi lại thế nào?": 0,
    "chuyển ngành có phải thi lại không": 0, "chuyen nganh co phai thi lai khong": 0,
    "Lỡ không đi thi thì sao?": 2, "Vắng thi vì ốm thì sao?": 0, "quên thi rồi phải làm sao": 2,
    "Em muốn chuyển được không?": 3, "Điều kiện chuyển ngành là gì?": 0, "Muốn chuyển trường thì sao?": 0,
    "Điểm của em bị sai thì làm sao?": 3, "Thắc mắc về điểm thì hỏi ai?": 3, "Phúc tra điểm thi thế nào?": 0,
    "Xin giấy xác nhận ở đâu?": 4, "Giấy xác nhận sinh viên xin ở đâu?": 0,
    "Điều kiện học bổng là gì?": 3, "Học bổng khuyến khích học tập cần GPA bao nhiêu?": 0,
    "học bổng ngoài có cần đăng ký không": 0,
    "Rút môn được không?": 3, "Lớp bị hủy vì không đủ sinh viên thì sao?": 0, "Hạn rút môn khi nào?": 0,
    "Điều kiện xét tốt nghiệp là gì?": 0, "Học phí kỳ này bao nhiêu?": 0, "Đăng ký học phần thế nào?": 0,
}


@pytest.mark.parametrize("question, count", CASES.items())
def test_each_term_branches_only_when_unsettled(question, count):
    assert len(ambiguity.readings(question)) == count


def result(name, extra_blocks=()):
    blocks = [f"[Nguồn: {name}.md | Điều 1]\nNội dung {name}.", *extra_blocks]
    status = RetrievalStatus(linear=True, graph=False, selected_mode=RetrievalMode.LINEAR, selection_reason="test")
    citation = Citation(id=name, source=f"{name}.md", section="Điều 1", excerpt="x", score=1.0, retriever="linear")
    return RegulationSearchResult(query=name, citations=[citation], context="\n\n".join(blocks), retrieval=status)


def test_each_reading_adds_its_own_passages_and_the_model_is_told_to_answer_all(tmp_path):
    from skills.student_qa.scripts.service import StudentAdvisoryService
    service = StudentAdvisoryService.__new__(StudentAdvisoryService)
    searches = {"nghỉ học được ko": result("bao-luu")}
    for reading in ambiguity.TERMS[0].readings:
        searches[reading.query] = result(reading.label.split()[0] + str(len(reading.query)))
    service.regulations_tool = type("Tool", (), {"search": lambda self, request: searches[request.query]})()
    service.linear = type("Linear", (), {"restore_diacritics": staticmethod(lambda text: text)})()
    seen = {}

    def generate(question, context, previous=None, attachment=None):
        seen.update(question=question, context=context)
        return "trả lời", "deepseek"

    with patch.object(service, "_generate", side_effect=generate, create=True):
        answer = service.answer("nghỉ học được ko", RetrievalMode.AUTO)
    assert seen["context"].count("[Nguồn: ") == 4  # the first search plus one per reading
    assert "Không tự chọn một trường hợp" in seen["question"] and "nghỉ học tạm thời (bảo lưu)" in seen["question"]
    assert len(answer.citations) == 4


def test_student_wording_reaches_both_prompts():
    # "muốn rút đơn thôi học" was answered as how to submit one, "3.2 là loại gì" as a language level.
    from pathlib import Path
    from app.core.persona import student_wording
    from app.core.tasks import intents as task_intents
    assert "rút lại đơn X đã nộp" in student_wording.STUDENT_WORDING
    template = Path(task_intents.__file__).with_name("intent_prompt.txt").read_text(encoding="utf-8")
    assert "{wording}" in template
    source = Path(__file__).resolve().parents[2] / "skills" / "student_qa" / "scripts" / "service.py"
    assert "{STUDENT_WORDING}" in source.read_text(encoding="utf-8")
