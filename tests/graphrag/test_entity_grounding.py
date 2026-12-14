import unittest

from scripts.check_entity_grounding import fold, grounding_report

UNITS = [{"id": "u1", "text": "Phòng Đào tạo 202A-C1 tiếp nhận đơn. Học phần IT3011 Cấu trúc dữ liệu."},
         {"id": "u2", "text": "Sinh viên đăng ký học bổng Trần Đại Nghĩa học kỳ 2026.1 trên eHUST."}]
ALIASES = {"BAN ĐÀO TẠO": ["Phòng Đào tạo"]}


class GroundingTests(unittest.TestCase):
    def test_fold_ignores_case_accents_and_punctuation(self):
        self.assertEqual(fold("ĐĂNG KÝ, Học-bổng"), "dang ky hoc bong")

    def test_named_entities_need_their_name_or_reviewed_alias_in_their_own_chunk(self):
        entities = [{"title": "IT3011", "type": "HocPhan", "text_unit_ids": ["u1"]},
                    {"title": "BAN ĐÀO TẠO", "type": "ToChuc", "text_unit_ids": ["u1"]},   # alias in source
                    {"title": "IT9999", "type": "HocPhan", "text_unit_ids": ["u1"]},       # not in source
                    {"title": "EHUST", "type": "HeThong", "text_unit_ids": ["u1"]}]        # only in another chunk
        report = grounding_report(entities, UNITS, ALIASES)
        self.assertEqual((report["named_grounded"], report["named_total"]), (2, 4))
        self.assertEqual({e["title"] for e in report["ungrounded_named"]}, {"IT9999", "EHUST"})

    def test_descriptive_titles_are_scored_by_word_share(self):
        entities = [{"title": "Đăng ký học bổng Trần Đại Nghĩa học kỳ 2026.1", "type": "ThuTuc", "text_unit_ids": ["u2"]},
                    {"title": "Hoàn học phí khi rút học phần", "type": "ThuTuc", "text_unit_ids": ["u2"]}]
        report = grounding_report(entities, UNITS)
        self.assertEqual((report["described_ok"], report["described_total"]), (1, 2))
        self.assertEqual(report["weak_described"][0]["title"], "Hoàn học phí khi rút học phần")


if __name__ == "__main__":
    unittest.main()
