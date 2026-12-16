"""Link policy for model answers (review F026): a model-written answer carries the addresses of its sources
(ChatResponse.links) and the chat makes only those clickable; a reply the app composes carries None."""
from unittest.mock import patch

from app.core.chat.api import ChatResponseOut
from app.core.settings import AppSettings
from app.core.tasks.helpers import reply
from app.schemas import Citation, RetrievalMode
from app.skill_runtime.custom_skills import skills
from app.core.links import MAX_SOURCE_LINKS, source_links
from app.skill_runtime.student_qa.regulations.search import GRAPH_HEADER
from app.skill_runtime.student_qa.service import StudentAdvisoryService, answer_links
from app.skill_runtime.study_projects import project_advisor
from tests.models.test_advisory_model_budget import FakeOpenAI, fake  # noqa: F401  (the fake model and its fixture)

CONTEXT = (
    "[Nguồn: kb_17__hd-thu-tuc_09.md | Hạng mục thủ tục | Trang: https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao]\n"
    "Mẫu đơn tại đây (https://ctt-sis.hust.edu.vn/Content/BieuMau/Don.doc). Đăng ký tại https://qldt.hust.edu.vn/.\n\n"
    "[Nguồn: kb_04__qd5445_01.md | Điều 6]\nXem lại https://qldt.hust.edu.vn/ khi cần."
    f"\n\n{GRAPH_HEADER}\nTổng hợp: https://graph-made-up.example.com/x"
)


def test_source_links_in_order_without_repeats_or_trailing_punctuation():
    assert source_links(CONTEXT.split(GRAPH_HEADER)[0], None, "") == [
        "https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao",
        "https://ctt-sis.hust.edu.vn/Content/BieuMau/Don.doc",
        "https://qldt.hust.edu.vn/",
    ]
    many = " ".join(f"https://a.vn/{index}" for index in range(MAX_SOURCE_LINKS + 5))
    assert len(source_links(many)) == MAX_SOURCE_LINKS


def test_balanced_parentheses_stay_in_the_address():
    # Official form files are named "…(NEW).doc"; an unmatched ")" still ends the address.
    text = ("Mẫu: https://ctt.hust.edu.vn/files/don_xet_tot_nghiep(NEW).doc. Tải [tại đây]"
            "(https://ctt.hust.edu.vn/files/Bieu%20mau%20(kem%20Quy%20che).pdf). (xem https://qldt.hust.edu.vn/a)")
    assert source_links(text) == ["https://ctt.hust.edu.vn/files/don_xet_tot_nghiep(NEW).doc",
                                  "https://ctt.hust.edu.vn/files/Bieu%20mau%20(kem%20Quy%20che).pdf",
                                  "https://qldt.hust.edu.vn/a"]


def test_answer_links_leave_out_the_graphrag_summary_and_add_the_cited_pages():
    cited = Citation(id="1", source="a.md", section="Mục", excerpt="", score=1.0, url="https://ctt.hust.edu.vn/QCDT.pdf")
    links = answer_links(CONTEXT, [cited])
    assert "https://graph-made-up.example.com/x" not in links
    assert links[-1] == "https://ctt.hust.edu.vn/QCDT.pdf"
    assert "https://qldt.hust.edu.vn/" in links
    assert answer_links(f"{GRAPH_HEADER}\nhttps://graph-only.example.com") == []  # a GraphRAG-only answer


def test_regulations_answer_carries_its_source_links_not_the_attachments(tmp_path):
    folder = tmp_path / "input"
    folder.mkdir()
    (folder / "bao_luu.md").write_text(
        "# Bảo lưu\n\n## Thủ tục bảo lưu\n\nSinh viên xin bảo lưu nộp đơn trực tuyến tại https://ctt.hust.edu.vn/bao-luu.\n",
        encoding="utf-8")
    service = StudentAdvisoryService(AppSettings(root=tmp_path, input_dir=folder, output_dir=tmp_path / "out",
                                                 graph_enabled=False))
    planted = "Nộp tại [cổng HUST](https://hust-login.example.com/a)"  # as if copied from the attached file
    with patch.object(service, "_generate", return_value=(planted, "deepseek")):
        response = service.answer("thủ tục bảo lưu", RetrievalMode.LINEAR,
                                  attachment="Đăng nhập https://hust-login.example.com/a để bảo lưu")
    assert "https://ctt.hust.edu.vn/bao-luu" in response.links
    assert "https://hust-login.example.com/a" not in response.links
    # The field reaches the browser in /v1/chat and the stream's final event.
    assert ChatResponseOut.model_validate(response.model_dump()).model_dump(mode="json")["links"] == response.links


def test_app_composed_replies_keep_their_links_and_model_text_can_opt_in():
    assert reply("Mở /connections để kết nối.").links is None
    assert reply("Bạn muốn làm gì?", "needs_information", links=[]).links == []
    assert ChatResponseOut.model_validate(reply("x").model_dump()).model_dump(mode="json")["links"] is None


def test_project_answer_links_come_from_the_project_passages(fake, monkeypatch):
    monkeypatch.setattr(project_advisor.project_store, "require_project", lambda project_id: {
        "name": "Đồ án", "subject": "Mạng", "level": "", "student_goal": "", "deadlines": "",
        "custom_instructions": "Xem https://student-note.example.com", "student_notes": ""})
    monkeypatch.setattr(project_advisor.project_documents, "relevant_chunks", lambda project_id, question: [
        (1.0, "giao_trinh.pdf", "đoạn 1", "Tài liệu gốc: https://www.rfc-editor.org/rfc/rfc9293.")])
    fake.replies = {"main-model": "Đọc https://www.rfc-editor.org/rfc/rfc9293", "backup-1": "", "backup-2": ""}
    result = project_advisor.answer("p1", "TCP là gì?")
    assert result.links == ["https://www.rfc-editor.org/rfc/rfc9293"]


def test_user_skill_answer_links_come_from_the_installed_skill(fake, monkeypatch):
    monkeypatch.setattr(skills, "get_enabled_skill", lambda skill_id, question="": {
        "name": "Ôn thi", "instructions": "Dùng đề mẫu ở https://exams.example.edu/de", "context": "",
        "loaded_files": ["SKILL.md"]})
    monkeypatch.setattr(skills, "log_skill_event", lambda *args: None)
    fake.replies = {"main-model": "Xem https://exams.example.edu/de", "backup-1": "", "backup-2": ""}
    result = skills.execute_skills(["exam"], "Ôn thi giúp mình", "manual", "test")
    assert result.links == ["https://exams.example.edu/de"]
