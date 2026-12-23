"""Step lines name what the turn did with its own data, not a fixed sentence per stage (owner, 2026-11-30)."""
from types import SimpleNamespace

from app.core import progress
from app.core.tasks.task_agent import action_words, task_step
from app.core.progress import Turn, reporting_to
from app.core.tasks.intent_schema import Intent
from app.skill_runtime.student_qa.service import found_detail


def test_a_step_gets_what_it_found_while_it_runs_and_only_then():
    events = []
    turn = Turn()
    with reporting_to(lambda kind, payload: events.append((kind, payload)), turn):
        progress.report("Tìm trong quy chế: " + progress.quoted("điều kiện tốt nghiệp"))
        progress.detail("6 đoạn từ 2 văn bản")
        progress.report("Soạn câu trả lời")
    assert turn.steps[0] == {"id": 1, "kind": "tool_call", "title": "Tìm trong quy chế: “điều kiện tốt nghiệp”",
                             "state": "done", "detail": "6 đoạn từ 2 văn bản"}
    assert "detail" not in turn.steps[1]
    assert ("step", {**turn.steps[0], "state": "running"}) in events  # the detail reaches the page at once


def test_quoted_keeps_the_question_short_on_a_word_boundary():
    long = "sinh viên bị cảnh báo học tập mức hai thì được đăng ký tối đa bao nhiêu tín chỉ trong học kỳ chính"
    shown = progress.quoted(long, 40)
    assert shown.startswith("“sinh viên") and shown.endswith("…”") and len(shown) <= 43


def test_the_search_step_names_the_documents_it_found():
    cite = lambda title: SimpleNamespace(title=title, source="kb.md")
    searched = SimpleNamespace(citations=[cite("Quy chế đào tạo"), cite("Quy chế đào tạo"), cite("Sổ tay CTSV")],
                               retrieval=SimpleNamespace(graph=True, selected_mode="hybrid", selection_reason=""))
    assert found_detail(searched) == ("3 đoạn từ 2 văn bản: Quy chế đào tạo; Sổ tay CTSV"
                                      " · có thêm đồ thị tri thức (GraphRAG)")
    assert found_detail(SimpleNamespace(citations=[], retrieval=SimpleNamespace(graph=False, selection_reason=""))).startswith("Không thấy")


def test_task_steps_name_the_action_and_its_size():
    intent = Intent(action="calendar_add", events=[{"title": "Học", "day": "2026-12-01", "start": "08:00"},
                                                   {"title": "Ôn", "day": "2026-12-02", "start": "08:00"}])
    assert task_step(intent) == ("Tạo lịch", "2 lịch")
    assert action_words("advisory") == "hỏi quy chế, thủ tục"
