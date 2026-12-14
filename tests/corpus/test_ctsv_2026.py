"""Spot values of the 2026 student-affairs documents, checked against the signed PDFs.

Sources: qd10370-2026 (Quy chế công tác sinh viên), hd-khung-ky-luat-2026 (khung xử lý kỷ luật),
hd-ren-luyen-2026 (đánh giá kết quả rèn luyện). See data/corpus_sources/<id>/verify.md.
"""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
UPDATES = ROOT / "data/corpus_updates"


def table_rows(text):
    return {cells[0]: cells for cells in
            ([c.strip() for c in line.strip().strip("|").split("|")]
             for line in text.splitlines() if line.startswith("| ") and not line.startswith("| ---"))}


class StudentAffairs2026Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.regulation = "\n".join(p.read_text(encoding="utf-8") for p in (UPDATES / "qd10370-2026").glob("*.md"))
        cls.discipline = (UPDATES / "hd-khung-ky-luat-2026/hd-khung-ky-luat-2026__14_ky_luat.md").read_text(encoding="utf-8")
        cls.conduct = (UPDATES / "hd-ren-luyen-2026/hd-ren-luyen-2026__13_ren_luyen.md").read_text(encoding="utf-8")
        cls.frame = table_rows(cls.discipline)
        cls.points = table_rows(cls.conduct)

    def test_regulation_has_all_52_articles_once(self):
        numbers = [int(n) for n in re.findall(r"(?m)^## Điều (\d+) — Quy chế công tác sinh viên 2026", self.regulation)]
        self.assertEqual(sorted(numbers), list(range(1, 53)))

    def test_discipline_statute_of_limitations(self):
        self.assertIn("Thời hiệu xử lý kỷ luật là 12 tháng đối với hành vi vi phạm đến mức phải kỷ luật bằng hình thức khiển trách",
                      self.regulation)

    def test_disciplinary_council_meets_within_10_working_days(self):
        self.assertIn("trong thời hạn 10 ngày làm việc kể từ ngày được thành lập", self.regulation)

    def test_frame_ai_in_exam(self):
        self.assertEqual(self.frame["I.5"][2:7], ["—", "—", "Lần 1", "Lần 2", "Lần 1: đình chỉ 1 học kỳ"])

    def test_frame_exam_impersonation(self):
        self.assertEqual(self.frame["I.7"][4:7], ["Lần 1", "Lần 2", "Lần 1: đình chỉ 1 năm học"])

    def test_frame_smoking(self):
        self.assertEqual(self.frame["III.1"][2:6], ["Lần 3", "Lần 4", "—", "—"])

    def test_frame_fighting(self):
        self.assertEqual(self.frame["IV.5"][2:6], ["—", "Lần 1", "Lần 2", "Lần 3"])

    def test_frame_has_31_violations(self):
        self.assertEqual(len([k for k in self.frame if re.fullmatch(r"[IV]+\.\d+", k)]), 31)

    def test_conduct_classification(self):
        self.assertEqual(self.points["2"][1:], ["Từ 80 đến 89 điểm", "Tốt"])
        self.assertEqual(self.points["5"][1:], ["Dưới 50 điểm", "Yếu"])

    def test_conduct_frame_values(self):
        self.assertEqual(self.points["2.3.3"][2:], ["MC", "6"])
        self.assertIn("TOEIC 600", self.points["2.3.3"][1])
        self.assertEqual(self.points["3.2.4"][2:], ["MC", "6"])
        self.assertEqual(self.points["5.3.1"][2:], ["MC", "15"])
        self.assertEqual(self.points["5.3.7"][2:], ["*", "6"])
        # "TCn" rows exist in both the frame tables and the summary table; points are the last column in both.
        self.assertEqual([self.points[f"TC{i}"][-1] for i in range(1, 6)], ["25", "20", "20", "15", "20"])

    def test_no_detached_vietnamese_tone_marks(self):
        for text in (self.regulation, self.discipline, self.conduct):
            self.assertIsNone(re.search(r"[̣̀́̃̉]|[ḅḍḥḳḷṃṇṛṣṭṿẉẓ]", text))
        self.assertIn("Hội đồng đánh giá rèn luyện", self.conduct)


if __name__ == "__main__":
    unittest.main()
