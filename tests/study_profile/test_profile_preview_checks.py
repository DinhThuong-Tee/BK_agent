"""Study-profile fixes found by checking the manual test script against skill_specs 7.5 (2026-11-26):
grades in the read table, the prerequisite verdict, conflicts and duplicates shown in the preview, prerequisite
loops refused, a grade off the scale named. No model call: intents are built by hand or by the code shortcuts."""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from app.core.tasks import intents as task_intents
from app.core.tasks.intent_schema import AcademicFact, Intent
from mcp_servers.services.study_profile import private_graph
from app.skill_runtime.study_profile.task_profile import StudyProfileTaskMixin
from app.core.routing_text import rule_text

NOW = datetime(2026, 11, 26, 10, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))


def write(*facts):
    return SimpleNamespace(credit_limit=None, used_credits=None, semester=None, events=[], facts=list(facts))


class ProfilePreviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.patch = patch.object(private_graph, "DB_PATH", Path(self.temp.name) / "graph.db")
        self.patch.start()
        self.skill = StudyProfileTaskMixin()

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def preview(self, *facts):
        state = {"pending": {"id": "t"}}
        return self.skill.index_document(write(*facts), state, None), state

    def test_read_table_shows_the_stored_grade(self):  # PRO-11, T-PRO-03
        private_graph.parse_and_index_document({"facts": [{"code": "IT1110", "grade": "B+", "credits": 4}]})
        answer = self.skill.graph_query(Intent(action="graph_query", query="IT1110"), {}, None).answer
        self.assertIn("điểm B+", answer)
        self.assertIn("theo dữ kiện bạn đã lưu", answer)

    def test_prerequisite_verdict_from_stored_facts(self):  # PRO-06, T-PRO-08
        private_graph.parse_and_index_document({"facts": [{"code": "MI1124", "prerequisites": ["MI1114"]}]})
        query = Intent(action="graph_query", query="MI1124")
        self.assertIn("Chưa kết luận được MI1124", self.skill.graph_query(query, {}, None).answer)
        private_graph.parse_and_index_document({"facts": [{"code": "MI1114", "grade": "A", "credits": 3}]})
        self.assertIn("Đủ điều kiện tiên quyết để học MI1124", self.skill.graph_query(query, {}, None).answer)
        private_graph.parse_and_index_document({"facts": [{"code": "MI1114", "grade": "F"}]}, replace_conflicts=True)
        self.assertIn("Chưa đủ điều kiện học MI1124", self.skill.graph_query(query, {}, None).answer)

    def test_read_table_shows_every_stored_field(self):  # review 2026-12-02 e
        private_graph.parse_and_index_document({
            "facts": [{"code": "MI1124", "prerequisite_groups": [["MI1114", "MI1111"]], "minimum_grade": "D",
                       "equivalents": ["MI1125"]},
                      {"code": "IT3080", "minimum_score": 5}],
            "semester": "20261", "credit_limit": 24, "used_credits": 18})
        answer = self.skill.graph_query(Intent(action="graph_query", query="MI1124"), {}, None).answer
        self.assertIn("Tiên quyết (mỗi nhóm cần một môn): MI1114 hoặc MI1111", answer)
        self.assertIn("Một trong: MI1114 hoặc MI1111", answer)
        self.assertIn("môn tiên quyết cần đạt tối thiểu D", answer)
        self.assertIn("Tương đương: MI1125", answer)
        answer = self.skill.graph_query(Intent(action="graph_query", query="IT3080"), {}, None).answer
        self.assertIn("môn tiên quyết cần điểm số tối thiểu 5", answer)
        answer = self.skill.graph_query(Intent(action="graph_query", query="20261"), {}, None).answer
        self.assertIn("giới hạn 24 tín chỉ", answer)
        self.assertIn("đang đăng ký 18 tín chỉ", answer)

    def test_a_course_without_stored_prerequisites_gets_no_verdict(self):
        private_graph.parse_and_index_document({"facts": [{"code": "IT1110", "grade": "B+"}]})
        answer = self.skill.graph_query(Intent(action="graph_query", query="IT1110"), {}, None).answer
        self.assertNotIn("điều kiện", answer)

    def test_conflict_shows_in_the_preview_and_needs_replace(self):  # PRO-02, T-PRO-09
        private_graph.parse_and_index_document({"facts": [{"code": "IT1110", "grade": "B+"}]})
        answer, state = self.preview(AcademicFact(code="IT1110", grade="A"))
        self.assertEqual(answer.task_status, "awaiting_confirmation")
        self.assertIn("đã lưu B+ → mới A", answer.answer)
        self.assertIn("chốt thay thế", answer.answer)
        self.assertTrue(state["pending"]["graph_conflict"])

    def test_duplicates_are_grouped_apart(self):  # T-PRO-05
        private_graph.parse_and_index_document({"facts": [{"code": "IT1110", "grade": "B+"}]})
        answer, state = self.preview(AcademicFact(code="MI1111", grade="A"), AcademicFact(code="IT1110", grade="B+"))
        self.assertIn("Thêm mới:\n• MI1111", answer.answer)
        self.assertIn("Bỏ qua vì trùng dữ kiện đã lưu: IT1110.", answer.answer)
        self.assertNotIn("graph_conflict", state["pending"])

    def test_prerequisite_loop_is_refused_before_and_at_the_write(self):  # PRO-05, T-PRO-10
        private_graph.parse_and_index_document({"facts": [{"code": "MI1124", "prerequisites": ["MI1114"]}]})
        answer, state = self.preview(AcademicFact(code="MI1114", prerequisites=["MI1124"]))
        self.assertEqual(answer.task_status, "needs_information")
        self.assertIn("vòng MI1114 → MI1124 → MI1114", answer.answer)
        with self.assertRaises(private_graph.RequestConflict):
            private_graph.parse_and_index_document({"facts": [{"code": "MI1114", "prerequisites": ["MI1124"]}]})
        self.assertIsNone(private_graph.node("prerequisite:MI1114"))

    def test_restating_a_prerequisite_the_other_way_round_is_not_a_loop(self):
        private_graph.parse_and_index_document({"facts": [{"code": "MI1124", "prerequisites": ["MI1114"]}]})
        # MI1124's own prerequisites are replaced, so the old edge into MI1124 no longer counts.
        self.assertIsNone(private_graph.prerequisite_cycle([{"code": "MI1124", "prerequisites": []},
                                                            {"code": "MI1114", "prerequisites": ["MI1124"]}]))


class ProfileRoutingTests(unittest.TestCase):
    def test_own_eligibility_reads_the_profile(self):  # T-PRO-08, T-X-03 step 3
        self.assertTrue(task_intents.is_task("Mình đủ điều kiện học MI1124 chưa?"))
        self.assertFalse(task_intents.is_task("Điều kiện học MI1124 là gì?"))

if __name__ == "__main__":
    unittest.main()


class OwnResultsRoutingTests(unittest.TestCase):
    """T-PRO-01/03: questions about the student's own saved results went to student-qa before the model saw them."""

    def test_own_results_read_the_profile(self):
        for text, query in (("Mình đã qua những môn nào?", ""), ("IT1110 mình được mấy điểm?", "IT1110"),
                            ("Xem bảng điểm của mình", ""), ("Điểm MI1114 của em là gì?", "MI1114")):
            self.assertEqual(task_intents.own_results_query(rule_text(text)), query, text)
            self.assertTrue(task_intents.is_task(text), text)

    def test_questions_about_the_rules_stay_with_student_qa(self):
        for text in ("Được mấy điểm thì qua môn?", "Sinh viên đã qua những môn nào thì được xét tốt nghiệp?",
                     "Điểm B+ quy ra thang 4 là bao nhiêu?"):
            self.assertIsNone(task_intents.own_results_query(task_intents.rule_text(text)), text)
            self.assertFalse(task_intents.is_task(text), text)
