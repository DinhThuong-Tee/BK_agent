"""Sample image-reviewed K71 Appendix V–VIII table cells."""

import unittest

from scripts.build_k71_part_a_verify import K71, rows_for


class K71PartCTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = K71.read_text(encoding="utf-8")

    def cell(self, marker, row_key, column):
        headers, rows = rows_for(self.text, marker)
        row = next(row for row in rows if row[0] == row_key or len(row) > 1 and row[1] == row_key)
        return row[headers.index(column)]

    def test_french_pfiev_semester(self):
        self.assertEqual(self.cell("## Phụ lục V Bảng 5.1", "FL1803", "Nhóm 2"), "Kỳ 1")

    def test_french_tcf_b2(self):
        self.assertEqual(self.cell("## Phụ lục V Bảng 5.3", "DELF B2", "Chứng chỉ TCF"), "400 ÷ 499")

    def test_german_dsd_merged(self):
        self.assertEqual(self.cell("## Phụ lục VI Bảng 6.2", "B1", "DSD"), "DSD1")
        self.assertEqual(self.cell("## Phụ lục VI Bảng 6.2", "C1", "DSD"), "DSD2")

    def test_japanese_iot_semester(self):
        self.assertEqual(self.cell("## Phụ lục VII Bảng 7.2", "JP1121", "Nhóm 2"), "Kỳ 1")

    def test_japanese_jlpt_n3(self):
        self.assertEqual(self.cell("## Phụ lục VII Bảng 7.4", "N3", "Bậc trình độ theo KNLNNVN"), "Bậc 4")

    def test_korean_topik_6(self):
        self.assertEqual(self.cell("## Phụ lục VIII mục 6", "TOPIK 6", "Bậc trình độ theo KNLNNVN"), "Bậc 6")


if __name__ == "__main__":
    unittest.main()
