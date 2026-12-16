import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.skill_runtime.student_qa.regulations import retrieval
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever


# Like the real forms page: it matches the question mainly through its title, its body is a link list.
FORMS = """## Biểu mẫu đồ án tốt nghiệp
Danh sách biểu mẫu: mẫu số 1, mẫu số 2, phiếu giao đề tài, phiếu đánh giá. Tải tại đây."""
K68 = """## Phụ lục 3 Bảng 3.2 — Quy định ngoại ngữ từ K68
Chương trình chuẩn K68: yêu cầu chuẩn tiếng Anh theo số tín chỉ tích lũy; để được xét nhận đồ án tốt nghiệp
sinh viên K68 cần trình độ tiếng Anh tương đương TOEIC 500 hoặc chứng chỉ quy đổi tương đương."""
FILLER = "## Mục {n}\nNội dung khác về học phí, ký túc xá, bảo hiểm y tế, thẻ sinh viên và lịch học số {n}."


class CohortHeadingBonusTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        root = Path(self.folder.name)
        (root / "forms.md").write_text(FORMS, encoding="utf-8")
        (root / "k68.md").write_text(K68, encoding="utf-8")
        for n in range(30):
            (root / f"filler{n:02}.md").write_text(FILLER.format(n=n), encoding="utf-8")
        self.retriever = LinearGraphRetriever(root)

    def tearDown(self):
        self.folder.cleanup()

    def first(self, question):
        return self.retriever.search(question, 5)[0].passage.source

    def test_named_cohort_outranks_title_only_match(self):
        question = "Sinh viên khóa K68 cần trình độ tiếng Anh nào để được xét nhận đồ án tốt nghiệp?"
        self.assertEqual(self.first(question), "k68.md")
        with patch.object(retrieval, "COHORT", re.compile(r"(?!)")):  # rule off: the title match wins
            self.assertEqual(self.first(question), "forms.md")

    def test_question_without_cohort_keeps_full_heading_bonus(self):
        self.assertEqual(self.first("Biểu mẫu xét nhận đồ án tốt nghiệp gồm những đơn nào?"), "forms.md")


# The older notice matches the question through its title; the current plan names the asked semester.
FEES_OLD = """## Lịch đóng học phí học kỳ
Thông báo kỳ 2026.1: tra cứu công nợ trên hệ thống."""
FEES_NEW = """## Kế hoạch thu học phí năm học
Lịch đóng học phí kỳ 2026.2 gồm đợt 1 và đợt 2 theo các tuần của khung kế hoạch."""


class SemesterHeadingBonusTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        root = Path(self.folder.name)
        (root / "old.md").write_text(FEES_OLD, encoding="utf-8")
        (root / "new.md").write_text(FEES_NEW, encoding="utf-8")
        for n in range(30):
            (root / f"filler{n:02}.md").write_text(FILLER.format(n=n), encoding="utf-8")
        self.retriever = LinearGraphRetriever(root)

    def tearDown(self):
        self.folder.cleanup()

    def test_semester_codes(self):
        self.assertEqual(retrieval._semesters("học kỳ 2026.2, kỳ 20251 và (2025.3)"), {"2026.2", "2025.1", "2025.3"})
        self.assertEqual(retrieval._semesters("phiên bản 2023.1.0, năm 2026-2027, MSSV 202405234"), set())

    def test_named_semester_outranks_title_only_match(self):
        question = "Lịch đóng học phí học kỳ 2026.2 đợt 1 và đợt 2 là khi nào?"
        self.assertEqual(self.retriever.search(question, 5)[0].passage.source, "new.md")
        self.retriever.passage_semesters = [set() for _ in self.retriever.passages]
        with patch.object(retrieval, "SEMESTER", re.compile(r"(?!)")):  # rule off: the title match wins
            self.assertEqual(self.retriever.search(question, 5)[0].passage.source, "old.md")


if __name__ == "__main__":
    unittest.main()
