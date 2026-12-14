"""Regression checks for six visually verified QĐ 12006 table cells."""

import unittest
from pathlib import Path

from scripts.qd12006_tables import ROOT, STANDARD, SPECIAL, TROY, CONVERT_UG


class QD12006TablesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = (ROOT / "data/corpus_updates/qd12006-2026/qd12006-2026__11_hoc_phi.md").read_text(encoding="utf-8")

    def test_khoa_hoc_may_tinh_700(self):
        self.assertIn(("Khoa học máy tính", "700"), STANDARD)
        self.assertIn("| Khoa học máy tính | 700 |", self.text)

    def test_toan_tin_680(self):
        self.assertIn(("Toán tin", "680"), STANDARD)
        self.assertIn("| Toán tin | 680 |", self.text)

    def test_kt_hoa_hoc_620(self):
        self.assertIn(("KT hóa học", "620"), STANDARD)
        self.assertIn("| KT hóa học | 620 |", self.text)

    def test_global_ict_other_courses_900(self):
        self.assertIn(("Global ICT", "750", "900"), SPECIAL)
        self.assertIn("| Global ICT | 750 | 900 |", self.text)

    def test_troy_k71_34_million_per_semester(self):
        self.assertIn(("TROY-BA", "K71", "34"), TROY)
        self.assertIn("| TROY-BA | K71 | 34 |", self.text)
        self.assertIn("Đơn vị: triệu đồng/học kỳ", self.text)

    def test_undergraduate_graduation_internship_2_5(self):
        self.assertIn(("Thực tập tốt nghiệp", "1 TCHT", "2,5 TCHP"), CONVERT_UG)
        self.assertIn("| Thực tập tốt nghiệp | 1 TCHT | 2,5 TCHP |", self.text)


if __name__ == "__main__":
    unittest.main()
