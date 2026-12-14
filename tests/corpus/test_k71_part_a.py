import unittest

from scripts.build_k71_part_a_verify import K71, rows_for


class K71PartATest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = K71.read_text(encoding="utf-8")
        cls.h1, cls.a1 = rows_for(cls.text, "## Phụ lục I — Quy định ngoại ngữ K71")
        cls.h2, cls.a2 = rows_for(cls.text, "## Phụ lục II Bảng 2.1 — Quy định ngoại ngữ K71")

    def language(self, program):
        return next(row[2] for row in self.a1 if row[1] == program)

    def score(self, rank, certificate):
        return next(row[self.h2.index(certificate)] for row in self.a2 if row[1] == rank)

    def test_korean_program(self):
        self.assertEqual(self.language("CTĐT Tiếng Hàn Khoa học và Công nghệ"), "Tiếng Hàn Quốc")

    def test_elitech_accounting(self):
        self.assertEqual(self.language("Kế toán"), "Tiếng Anh")

    def test_vept_bac_1_1(self):
        self.assertEqual(self.score("Bậc 1.1", "VEPT"), "10÷19")

    def test_ielts_bac_3_1(self):
        self.assertEqual(self.score("Bậc 3.1", "IELTS Academic"), "4.0÷4.5")

    def test_toeic_listening_bac_3_2(self):
        self.assertEqual(self.score("Bậc 3.2", "TOEIC Nghe"), "335÷395")

    def test_toefl_ibt_bac_6(self):
        self.assertEqual(next(row[self.h2.index("TOEFL iBT")] for row in self.a2 if row[0] == "Bậc 6"), "115÷120")

    def test_section_counts(self):
        self.assertEqual(self.text.count("## Điều "), 7)
        self.assertEqual(self.text.count("## Quyết định ban hành, Điều "), 2)
        self.assertEqual(self.text.count("## Phụ lục "), 22)

    def test_a2_key_merged_for_bac_2(self):
        for rank in ("Bậc 2.1", "Bậc 2.2", "Bậc 2.3"):
            self.assertEqual(self.score(rank, "Cambridge Assessment English"), "A2 KEY")


if __name__ == "__main__":
    unittest.main()
