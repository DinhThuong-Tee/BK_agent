"""The note that names the passages holding for some students only (app/skill_runtime/student_qa/scope.py)."""
import pytest

from app.skill_runtime.student_qa.scope import narrow_scope, scope_note


def passage(section, level="đại học", cohort="không nêu riêng", programme="không nêu riêng.", page=" | Trang: https://a.vn/x"):
    return f"[Nguồn: f.md | {section}{page}]\n> Áp dụng: {level}; khóa: {cohort}; chương trình: {programme}\nNội dung."


@pytest.mark.parametrize("cohort, programme", [
    ("không nêu riêng", "không nêu riêng."),
    ("tất cả các khóa đang học", "đại học hệ chính quy văn bằng thứ nhất (Điều 2 khoản 2)."),
    ("không nêu riêng", "theo Điều 1, 9."),
    ("không nêu riêng", "đại học chính quy; yêu cầu cụ thể theo phụ lục."),
])
def test_general_passages_need_no_note(cohort, programme):
    assert scope_note(passage("Điều 1", cohort=cohort, programme=programme)) == ""


def test_cohort_programme_and_level_are_narrow():
    assert narrow_scope(passage("x", cohort="K68–K69 (K70, K71 có quy định riêng)",
                                programme="chính quy, trừ ngành Ngôn ngữ Anh (Điều 1).")) == (
        "K68–K69 (K70, K71 có quy định riêng); chính quy, trừ ngành Ngôn ngữ Anh (Điều 1)")
    assert narrow_scope(passage("x", cohort="['K71']")) == "K71"
    assert narrow_scope(passage("x", level="thạc sĩ")) == "bậc thạc sĩ"
    assert narrow_scope("[Nguồn: f | x]\nKhông có dòng phạm vi.") == ""


def test_passages_of_one_scope_share_a_line():
    exchange = "người học tham gia chương trình trao đổi, hợp tác (Điều 1)."
    note = scope_note("\n\n".join([passage("Điều 9"), passage("Điều 2", programme=exchange),
                                   passage("Điều 3", programme=exchange, page="")]))
    assert note.count("- Chỉ áp dụng cho") == 1
    assert "“Điều 2”, “Điều 3”" in note and "Điều 9" not in note


def test_note_is_in_the_message_after_the_question(monkeypatch):
    from types import SimpleNamespace
    from app.skill_runtime.student_qa import service

    seen = {}
    advisor = service.StudentAdvisoryService.__new__(service.StudentAdvisoryService)
    advisor.config = SimpleNamespace(advisory_model="m", advisory_fallback_models=())
    monkeypatch.setattr(service.llm, "model_ready", lambda *a, **k: True)
    monkeypatch.setattr(service.llm, "routed", lambda: False)
    monkeypatch.setattr(advisor, "_ask_model", lambda model, prompt: seen.setdefault("prompt", prompt))
    advisor._generate("Chứng chỉ còn hạn bao lâu?", passage("Bảng 1", cohort="K68–K69"))
    question, context = seen["prompt"].split("NGỮ CẢNH:")
    assert "Chỉ áp dụng cho K68–K69: “Bảng 1”" in question
    assert "> Áp dụng:" in context
