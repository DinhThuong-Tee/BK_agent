"""Questions asking for a form get the passages that name the form and carry its link first."""
from pathlib import Path

import pytest

from app.contracts.regulations import RegulationSearchInput
from app.core.settings import AppSettings
from app.schemas import RetrievalMode
from app.skill_runtime.student_qa.regulations.search import wants_form
from app.skill_runtime.student_qa.service import StudentAdvisoryService


@pytest.mark.parametrize("question", ["bạn có đơn bảo lưu không", "ban co don bao luu khong", "mẫu đơn phúc tra điểm",
                                      "xin form đăng ký", "biểu mẫu chuyển ngành", "đơn xin thôi học"])
def test_form_requests(question):
    assert wants_form(question)


@pytest.mark.parametrize("question", ["Đơn vị nào phụ trách học bổng?", "thủ tục đơn giản không", "Điều kiện bảo lưu là gì?",
                                      "Học phí K68 bao nhiêu?"])
def test_not_form_requests(question):
    assert not wants_form(question)


def test_form_row_with_link_comes_first(tmp_path):
    folder = tmp_path / "input"
    folder.mkdir()
    notes = "Bảo lưu là nghỉ học tạm thời. Điều kiện bảo lưu: đủ học kỳ. Thủ tục bảo lưu: nộp đơn bảo lưu. " * 4
    (folder / "kb_05_bao_luu__thamkhao_01.md").write_text(f"# Bảo lưu\n\n## Bảo lưu\n\n{notes}\n", encoding="utf-8")
    (folder / "kb_17_lien_he__hd-thu-tuc-2026_01.md").write_text(
        "# Thủ tục\n\n## Hạng mục thủ tục và mẫu đơn\n\n| 23. | Xin nghỉ học dài hạn (bảo lưu) | phòng 109 | "
        "Tải tại đây (https://ctt.hust.edu.vn/don-nghi-hoc.docx) |\n", encoding="utf-8")
    service = StudentAdvisoryService(AppSettings(root=tmp_path, input_dir=folder, output_dir=tmp_path / "out",
                                                 graph_enabled=False))
    found = service.regulations_tool.search(RegulationSearchInput(query="bạn có đơn bảo lưu không",
                                                                   mode=RetrievalMode.LINEAR))
    assert found.citations[0].source == "kb_17_lien_he__hd-thu-tuc-2026_01.md"
    plain = service.regulations_tool.search(RegulationSearchInput(query="Điều kiện bảo lưu là gì?",
                                                                   mode=RetrievalMode.LINEAR))
    assert plain.citations[0].source == "kb_05_bao_luu__thamkhao_01.md"


def test_official_text_kept_next_to_archive_notes():
    from collections import Counter
    from app.skill_runtime.student_qa.regulations.context_selection import RegulationSelection
    from app.skill_runtime.student_qa.regulations.retrieval import Passage, RetrievedPassage
    from app.skill_runtime.student_qa.regulations.search import with_official_passages

    def hit(source, score):
        return RetrievedPassage(Passage(source, source, "Mục", source, Counter(), set()), score)

    notes = [hit(f"kb_05__thamkhao_0{n}.md", 50 - n) for n in range(1, 7)]
    article = hit("kb_05__qd5445-2025_01.md", 42)      # third in BM25, crowded out of the six
    unrelated = hit("kb_09__qd1-2026_01.md", 10)        # below 60% of the best score

    class FakeBM25:
        def search(self, question, limit):
            return sorted([*notes, article, unrelated], key=lambda item: -item.score)[:limit]

    chosen = with_official_passages(RegulationSelection(notes, notes, "a3"), FakeBM25(), "q", 6)
    sources = [item.passage.source for item in chosen.citations]
    assert len(sources) == 6
    assert "kb_05__qd5445-2025_01.md" in sources and "kb_09__qd1-2026_01.md" not in sources
    assert "kb_05__thamkhao_06.md" not in sources       # the lowest-ranked note gave way
    official = [hit("kb_05__qd1-2025_01.md", 40), hit("kb_05__qd2-2025_01.md", 39)]
    already = RegulationSelection([*notes[:4], *official], [*notes[:4], *official], "a3")
    assert with_official_passages(already, FakeBM25(), "q", 6) is already
