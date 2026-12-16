import unittest
from pathlib import Path

from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever

ROOT = Path(__file__).resolve().parents[2]


class PostgraduateAndAliasRetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retriever = LinearGraphRetriever(ROOT / "input")

    def sections(self, question, limit=6):
        return [item.passage.section for item in self.retriever.search(question, limit)]

    def test_undergraduate_bao_luu_gets_the_undergraduate_article_not_the_masters_one(self):
        top = self.sections("Điều kiện và thủ tục xin bảo lưu kết quả học tập là gì?")
        self.assertTrue(any(s.startswith("Điều 16 — QĐ 5445") for s in top), top)
        self.assertFalse(any(s.startswith("Điều 35 — QĐ 5445") for s in top), top)

    def test_naming_a_postgraduate_level_keeps_the_masters_article_first(self):
        top = self.sections("Học viên thạc sĩ bảo lưu kết quả học tập thế nào?")
        self.assertTrue(top[0].startswith("Điều 35 — QĐ 5445"), top)

    def test_credit_limits_question_does_not_pull_postgraduate_registration(self):
        sources = [item.passage.source for item in self.retriever.search(
            "Sinh viên được đăng ký tối thiểu và tối đa bao nhiêu tín chỉ trong một học kỳ?", 6)]
        self.assertFalse(any(source.startswith("kb_33_") for source in sources), sources)
        self.assertIn("Điều 10 — QĐ 5445/QĐ-ĐHBK: Đăng ký học tập chương trình đại học",
                      self.sections("Sinh viên được đăng ký tối thiểu và tối đa bao nhiêu tín chỉ trong một học kỳ?"))


if __name__ == "__main__":
    unittest.main()
