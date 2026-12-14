import unittest

from scripts.rebuild_input import ROOT


class K70AppendixITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = (ROOT / "data/corpus_updates/qd10728-2025/qd10728-2025__09_ngoai_ngu.md").read_text(encoding="utf-8")
        cls.table = cls.text.split("## Phụ lục I — QĐ 10728/", 1)[1]

    def test_chinese_standard(self):
        self.assertIn("| Các CTĐT chuẩn | CTĐT Tiếng Trung Khoa học và Công nghệ | Tiếng Trung Quốc |", self.table)

    def test_global_ict(self):
        self.assertIn("| Các CTĐT Elitech tăng cường ngoại ngữ | Công nghệ thông tin Global ICT | Tiếng Anh |", self.table)

    def test_embedded_iot(self):
        self.assertIn("| Các CTĐT Elitech tăng cường ngoại ngữ | Hệ thống nhúng thông minh và IoT | Tiếng Nhật |", self.table)

    def test_french_pfiev(self):
        self.assertIn("| Các CTĐT Việt-Pháp PFIEV (mã tuyển sinh: EE-EP, TE-EP) | Các CTĐT Việt-Pháp PFIEV (mã tuyển sinh: EE-EP, TE-EP) | Tiếng Pháp |", self.table)

    def test_german_cooperation(self):
        self.assertIn("| Các CTĐT hợp tác/liên kết quốc tế | Cơ điện tử (Đại học Leibniz Hannover, Đức) | Tiếng Đức |", self.table)

    def test_conversion_merged_cells(self):
        part = self.text.split("| Bậc NLNNVN |", 1)[1].split("\n\n", 1)[0]
        rows = [[c.strip() for c in line.strip().strip("|").split("|")]
                for line in ("| Bậc NLNNVN |" + part).splitlines() if line.startswith("| ")]
        headers, data = rows[0], rows[1:]
        by_rank = {row[1]: row for row in data if row[1] != "—"}
        for rank in ("Bậc 2.1", "Bậc 2.2", "Bậc 2.3"):
            row = by_rank[rank]
            for column, value in (("CEFR", "A2"), ("APTIS ESOL", "A2"),
                                  ("PEIC", "Level 1"), ("Cambridge Assessment English", "A2 KEY"),
                                  ("Cambridge English Tests", "KET (120÷139)")):
                self.assertEqual(row[headers.index(column)], value)
        self.assertEqual(by_rank["Bậc 2.3"][headers.index("IELTS Academic")], "3.5")
        for rank in ("Bậc 3.1", "Bậc 3.2"):
            row = by_rank[rank]
            for column, value in (("CEFR", "B1"), ("APTIS ESOL", "B1"),
                                  ("PEIC", "Level 2"),
                                  ("Cambridge Assessment English", "B1 Preliminary/ B1 Business Preliminary")):
                self.assertEqual(row[headers.index(column)], value)


if __name__ == "__main__":
    unittest.main()
