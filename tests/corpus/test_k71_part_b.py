"""Sample image-reviewed cells in K71 Appendices III–IV."""

import unittest

from scripts.build_k71_part_a_verify import K71, rows_for


class K71PartBTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = K71.read_text(encoding="utf-8")

    def cell(self, marker, row_key, column):
        headers, rows = rows_for(self.text, marker)
        row = next(row for row in rows if row[1] == row_key or row[0] == row_key)
        return row[headers.index(column)]

    def test_standard_fl1135_group_5(self):
        self.assertEqual(self.cell("## Phụ lục III Bảng 3.1", "FL1135", "Nhóm 5"), "Kỳ 2")

    def test_standard_fl1134_group_2(self):
        self.assertEqual(self.cell("## Phụ lục III Bảng 3.1", "FL1134", "Nhóm 2"), "ĐK (Kỳ 4)")

    def test_standard_semester_3(self):
        self.assertIn("FL1133", self.cell("## Phụ lục III Bảng 3.2", "Đăng ký học tập cho học kỳ 3", "Yêu cầu"))

    def test_elitech_merged_group_1(self):
        self.assertEqual(self.cell("## Phụ lục IV Bảng 4.1", "FL1214", "Nhóm 1"), "Kỳ 1")
        self.assertEqual(self.cell("## Phụ lục IV Bảng 4.1", "FL1234", "Nhóm 1"), "ĐK (Kỳ 3)")

    def test_elitech_fl1231_group_2(self):
        self.assertEqual(self.cell("## Phụ lục IV Bảng 4.1", "FL1231", "Nhóm 2"), "Kỳ 2")

    def test_troy_ielts(self):
        self.assertIn("5.5 trở lên", self.cell("## Phụ lục IV Bảng 4.3", "Yêu cầu đầu khóa học", "Yêu cầu trình độ ngoại ngữ tối thiểu"))


if __name__ == "__main__":
    unittest.main()
