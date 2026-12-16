"""Keyword routing layers in front of the intent model (no model calls).

Every labelled message in evals/routing/*.jsonl must take its expected route. keyword_cases.jsonl covers the
collisions found on 2026-11-16 (đào tạo/tạo, thứ/thư, điện/điền, kỹ năng/skill, wifi/kết nối) and knowledge
questions without a question mark. keyword_holdout.jsonl and keyword_holdout2.jsonl were written by agents that did
not see the rules; they were measured first (61% and 63% on the old rules, 81% and 80% on the first rewrite) and
the misses were then fixed, so they are regression cases now, not held-out ones. timetable_holdout.jsonl went the
same way (2026-12-09): 48 messages about the saved timetable and its near misses, written by an agent that saw only
the label definitions; 42/48 on the first measure (no false claim; 5 timetable questions and 1 «từ A sang B đi thế
nào» missed), then the rules were widened.

holdout_v2.jsonl is hand-written and stays held out: its ids must be unique (with the prefix v2-) like every other
set, but its routes are measured with scripts/eval_routing_keywords.py --cases evals/routing/holdout_v2.jsonl, not
asserted here, so a miss is reported instead of being fixed against the set. An empty file is valid.
"""
import json
import unittest
from pathlib import Path

from app.core.routing_text import is_polite_request, looks_like_question, rule_text
from scripts.eval_routing_keywords import load, route

ROOT = Path(__file__).resolve().parents[2]
CASE_FILES = sorted((ROOT / "evals" / "routing").glob("*.jsonl"))
HOLDOUT_V2 = ROOT / "evals" / "routing" / "holdout_v2.jsonl"
REGRESSION_FILES = [path for path in CASE_FILES if path != HOLDOUT_V2]


class KeywordRoutingCasesTest(unittest.TestCase):
    def test_every_labelled_case_takes_its_route(self):
        self.assertGreaterEqual(len(REGRESSION_FILES), 3)
        for path in REGRESSION_FILES:
            for case in load(path):
                with self.subTest(path.name, id=case["id"], text=case["text"]):
                    self.assertEqual(route(case["text"]), case["expect"])

    def test_case_ids_are_unique(self):
        ids = [case["id"] for path in CASE_FILES for case in load(path)]
        self.assertEqual(len(ids), len(set(ids)))

    def test_holdout_v2_is_checked_for_ids_and_may_be_empty(self):
        self.assertIn(HOLDOUT_V2, CASE_FILES)  # so test_case_ids_are_unique covers it
        for case in load(HOLDOUT_V2):
            with self.subTest(id=case.get("id")):
                self.assertTrue(str(case["id"]).startswith("v2-"))
                self.assertLessEqual({"id", "text", "expect"}, set(case))
                self.assertLessEqual(set(case), {"id", "text", "expect", "why"})


class RoutingTextTest(unittest.TestCase):
    def test_folding_keeps_colliding_words_apart(self):
        self.assertIn("daotao", rule_text("Phòng Đào tạo"))
        self.assertIn("dienthoai", rule_text("Số điện thoại"))
        self.assertIn("thu_weekday 2", rule_text("học thứ 2"))
        self.assertIn("viet thu cam on", rule_text("Viết thư cảm ơn"))

    def test_words_folding_to_don_are_not_a_form(self):
        # Plan item D1: đón (pick up), dọn (tidy), đơn giản, đơn vị all fold to "don".
        from app.skill_runtime.student_requests.student_requests import requested_template
        for text in ("Mình cần đón em gái lúc 5h chiều", "Tôi cần dọn phòng trước thứ 7",
                     "minh can don em gai luc 5h", "Em muốn đơn giản hoá lịch học", "toi muon don dep lich"):
            with self.subTest(text):
                self.assertIsNone(requested_template(text))
        self.assertEqual(rule_text("Em muốn đơn giản hoá"), "em muon dongian hoa")
        self.assertEqual(requested_template("Mình cần đơn xin bảo lưu"), "leave")

    def test_questions_without_question_mark(self):
        for text in ("Học phí bao nhiêu", "Rút môn có bị tính học phí không", "Thủ tục gồm những gì",
                     "Tại sao tôi không đăng ký được", "Xem điểm ở đâu"):
            with self.subTest(text):
                self.assertTrue(looks_like_question(text))

    def test_polite_commands_are_not_questions(self):
        for text in ("Đặt lịch họp 9h sáng mai được không", "Nhắc mình nộp học phí nhé", "Tạo lịch học thứ 3 giúp mình"):
            with self.subTest(text):
                self.assertTrue(is_polite_request(text))
                self.assertFalse(looks_like_question(text))

    def test_plain_commands_are_not_questions(self):
        for text in ("Soạn đơn xin phúc tra điểm", "Viết thư cảm ơn thầy hướng dẫn", "Thêm lịch thi thứ 5"):
            with self.subTest(text):
                self.assertFalse(looks_like_question(text))


if __name__ == "__main__":
    unittest.main()
