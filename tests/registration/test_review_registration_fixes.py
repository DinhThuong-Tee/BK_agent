"""Review findings 2026-11-18 on class registration, the study profile and study projects
(F017, F023, F038, F045, F063, F099, F100, F119, F134–F137). No browser and no QLĐT: the portal is a fake."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.core.tasks.intent_schema import AcademicFact
from app.skill_runtime.academic_registration import qldt_portal, task_registration
from mcp_servers.services.academic_registration import class_table, timetable
from mcp_servers.services.study_profile import private_graph
from app.skill_runtime.study_profile import profile_delete
from app.skill_runtime.study_profile.task_profile import StudyProfileTaskMixin
from app.skill_runtime.study_projects import project_documents

HEADER = ["Kỳ", "Mã_lớp", "Mã_lớp_kèm", "Mã_HP", "Tên_HP", "Ghi_chú", "Thứ", "Thời_gian", "BĐ", "KT", "Kíp", "Tuần",
          "Phòng", "Cần_TN", "SLĐK", "SL_Max", "Loại_lớp"]


def row(code, course, day, clock, start, end, kip, weeks):
    return ["20261", code, code, course, "Môn", "", day, clock, start, end, kip, weeks, "D9-101", "NULL", "1", "50", "LT+BT"]


def sheet(*rows):
    return "\n".join("\t".join(item) for item in [HEADER, *rows])


class TimetableCellTests(unittest.TestCase):
    def test_weekday_spellings_are_read(self):  # F137
        for text in ("2", "T2", "Thứ 2", "thứ hai", "Hai"):
            self.assertEqual(timetable.weekday_of(text), "T2", text)
        self.assertEqual(timetable.weekday_of("Thứ Tư"), "T4")
        self.assertEqual(timetable.weekday_of("Chủ nhật"), "CN")
        self.assertIsNone(timetable.weekday_of("Thứ 9"))

    def test_unreadable_weekday_is_reported_not_silently_free(self):  # F137
        rows = timetable.parse_text(sheet(row("100001", "AC1000", "Thứ x", "0645-0910", "1", "3", "Sáng", "2-9")))
        self.assertEqual(rows[0]["meetings"], [])
        warnings = class_table.check_selection([{"class_code": "100001"}], rows)
        self.assertTrue(any("100001" in text and "Thứ x" in text for text in warnings), warnings)

    def test_session_spellings_and_inference_from_clock(self):  # F136
        for text, expected in (("C", "C"), ("Buổi chiều", "C"), ("S", "S"), ("tối", "T")):
            self.assertEqual(timetable.session_of(text), expected, text)
        self.assertEqual(timetable.session_of("", ["12:30", "14:55"]), "C")
        rows = timetable.parse_text(sheet(row("100001", "AC1000", "2", "", "1", "3", "", "2-9")))
        self.assertIsNone(rows[0]["meetings"][0]["session"])
        self.assertTrue(any("Kíp" in text for text in rows[0]["issues"]))
        self.assertIn("kíp chưa rõ", class_table.meeting_text(rows[0]["meetings"][0]))

    def test_afternoon_class_no_longer_clashes_with_morning_one(self):  # F136
        rows = timetable.parse_text(sheet(row("100001", "AC1000", "T2", "0645-0910", "1", "3", "S", "2-9"),
                                          row("100002", "AC2000", "T2", "1230-1455", "1", "3", "C", "2-9")))
        self.assertEqual([m["session"] for r in rows for m in r["meetings"]], ["S", "C"])
        self.assertFalse(class_table.check_selection([{"class_code": "100001"}, {"class_code": "100002"}], rows))

    def test_week_cells(self):  # F135, F134
        self.assertEqual(timetable.weeks_of("1–8"), list(range(1, 9)))
        self.assertEqual(timetable.weeks_of("1-8;10"), [*range(1, 9), 10])
        self.assertEqual(timetable.weeks_of("2 - 9, 11"), [*range(2, 10), 11])
        self.assertEqual(timetable.weeks_of("2-9,"), list(range(2, 10)))
        self.assertIsNone(timetable.weeks_of("2 9"))  # not week 29
        self.assertIsNone(timetable.weeks_of("0-5"))
        self.assertIsNone(timetable.weeks_of("-"))
        self.assertIsNone(class_table.week_list("-"))
        self.assertIsNone(class_table.week_list(","))

    def test_bad_week_cell_is_flagged_instead_of_crashing(self):  # F134, F135
        rows = timetable.parse_text(sheet(row("100001", "AC1000", "2", "0645-0910", "1", "3", "Sáng", "-"),
                                          row("100002", "AC2000", "3", "0645-0910", "1", "3", "Sáng", "2 9")))
        for item in rows:
            self.assertTrue(item["meetings"][0]["weeks_unknown"])
            self.assertNotIn("weeks", item["meetings"][0])
        warnings = class_table.check_selection([{"class_code": "100002"}], rows)
        self.assertTrue(any("Tuần “2 9”" in text for text in warnings), warnings)

    def test_clean_rows_have_no_issues(self):
        rows = timetable.parse_text(sheet(row("100001", "AC1000", "2", "0645-0910", "1", "3", "Sáng", "2-9,11-18")))
        self.assertNotIn("issues", rows[0])


class PlanBudgetTests(unittest.TestCase):  # F100
    def test_search_budget_is_not_reported_as_no_combination(self):
        table = [{"class_code": f"1000{index:02d}", "course_code": course, "kind": "LT+BT",
                  "meetings": [{"weekday": "T2", "session": "S", "periods": [1, 3]}]}
                 for index, course in enumerate(["AC1000", "AC1000", "AC2000", "AC2000"])]
        plan = class_table.plan_classes(["AC1000", "AC2000"], table, max_steps=1)
        self.assertTrue(plan["truncated"])
        self.assertTrue(any("có thể vẫn còn phương án" in text for text in plan["problems"]), plan["problems"])
        full = class_table.plan_classes(["AC1000", "AC2000"], table)
        self.assertFalse(full["truncated"])
        self.assertTrue(any(text.startswith("Không tìm được tổ hợp") for text in full["problems"]))


class FakePortal:
    def __init__(self, result):
        self.result, self.calls = result, []

    def run(self, *args):
        self.calls.append(args)
        return self.result


class PortalOutcomeTests(unittest.TestCase):  # F023
    def run_confirmed(self, result):
        # A fresh 'chốt': an older one is shown again before the portal is touched (skills review #35).
        state = {"pending": {"id": "t", "confirmed": True, "confirmed_at": task_registration.now_local().isoformat()}}
        task = state["pending"]
        task["selection"] = [{"class_code": "174410", "course_code": "AC2010"}]
        with patch.object(task_registration, "portal", FakePortal(result)):
            answer = task_registration.RegistrationTaskMixin().class_registration(SimpleNamespace(registration_operation=None), state, task, [])
        return state, answer

    def test_busy_keeps_the_confirmed_draft(self):
        state, answer = self.run_confirmed({"status": "busy", "message": "Cổng QLĐT đang thực hiện một yêu cầu khác."})
        self.assertEqual(answer.task_status, "waiting")
        self.assertIsNotNone(state["pending"])
        self.assertTrue(state["pending"]["confirmed"])

    def test_timeout_is_reported_as_interrupted(self):
        state, answer = self.run_confirmed({"status": "timeout", "message": "Cổng QLĐT không phản hồi sau 180 giây."})
        self.assertEqual(answer.task_status, "interrupted")
        self.assertIsNone(state["pending"])
        self.assertIn("không tự gửi lại", answer.answer)


class ClosedBrowserTests(unittest.TestCase):  # F038
    def test_a_closed_window_is_relaunched(self):
        portal = qldt_portal.QldtPortal(start_url="https://qldt.example/students")
        dead, stopped = SimpleNamespace(close=lambda: None), []
        portal.context, portal.playwright, portal.context_closed = dead, SimpleNamespace(stop=lambda: stopped.append(1)), True
        opened = []

        def open_page():
            opened.append(portal.context)
            return "page"
        with patch.object(portal, "_open_page", side_effect=open_page):
            self.assertEqual(portal._browser_page(), "page")
        self.assertEqual(opened, [None])  # launched fresh, not on the dead context
        self.assertEqual(stopped, [1])
        portal.executor.shutdown(wait=False)

    def test_closed_target_error_retries_once_with_a_new_browser(self):
        portal = qldt_portal.QldtPortal(start_url="https://qldt.example/students")
        portal.context, portal.playwright = SimpleNamespace(close=lambda: None), SimpleNamespace(stop=lambda: None)
        attempts = []

        def open_page():
            attempts.append(portal.context)
            if portal.context is not None:
                raise RuntimeError("Target page, context or browser has been closed")
            return "page"
        with patch.object(portal, "_open_page", side_effect=open_page):
            self.assertEqual(portal._browser_page(), "page")
        self.assertEqual(len(attempts), 2)
        portal.context = SimpleNamespace(close=lambda: None)
        with patch.object(portal, "_open_page", side_effect=TimeoutError("goto timeout")):
            with self.assertRaises(TimeoutError):  # a slow page is not a closed window: no relaunch
                portal._browser_page()
        portal.executor.shutdown(wait=False)


class PrivateGraphTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = patch.object(private_graph, "DB_PATH", Path(self.temp.name) / "graph.sqlite3")
        self.db.start()

    def tearDown(self):
        self.db.stop()
        self.temp.cleanup()

    def test_underscore_code_keeps_other_courses_prerequisite_groups(self):  # F119
        private_graph.parse_and_index_document({"facts": [{"code": "ABX1", "prerequisite_groups": [["MI1110", "MI1111"]]},
                                                          {"code": "AB_1", "prerequisite_groups": [["MI1120"]]}]})
        private_graph.parse_and_index_document({"facts": [{"code": "AB_1", "prerequisite_groups": [["MI1130"]]}]}, replace_conflicts=True)
        with closing(sqlite3.connect(private_graph.DB_PATH)) as conn:
            ids = {item[0] for item in conn.execute("SELECT id FROM nodes WHERE id LIKE 'prereqgroup:%'")}
        self.assertIn("prereqgroup:ABX1:0", ids)
        self.assertIn("prereqgroup:AB_1:0", ids)

    def test_deleting_underscore_code_keeps_other_courses_prerequisite_groups(self):  # F119, delete path
        private_graph.parse_and_index_document({"facts": [{"code": "ABX1", "prerequisite_groups": [["MI1110"]]},
                                                          {"code": "AB_1", "prerequisite_groups": [["MI1120"]]}]})
        planned = profile_delete.deletion_targets("course", "AB_1")
        self.assertNotIn("prereqgroup:ABX1:0", planned)
        self.assertIn("prereqgroup:AB_1:0", planned)
        profile_delete.remove_course("AB_1", confirm_multiple=True)
        self.assertIsNotNone(private_graph.node("prereqgroup:ABX1:0"))
        self.assertIsNone(private_graph.node("prereqgroup:AB_1:0"))

    def test_all_day_and_free_google_events_do_not_block(self):  # F017
        event = {"id": "e1", "title": "Họp nhóm", "day": "2026-10-26", "start": "09:00:00", "end": "10:00:00", "category": "personal"}
        remote = [{"id": "g1", "title": "Sinh nhật", "start": {"date": "2026-10-26"}, "end": {"date": "2026-10-27"}},
                  {"id": "g2", "title": "Rảnh", "transparency": "transparent",
                   "start": {"dateTime": "2026-10-26T09:00:00+07:00"}, "end": {"dateTime": "2026-10-26T10:00:00+07:00"}}]
        self.assertEqual(private_graph.detect_schedule_conflict([event], remote), [])
        busy = [{"id": "g3", "title": "Bận", "start": {"dateTime": "2026-10-26T09:30:00+07:00"}, "end": {"dateTime": "2026-10-26T10:30:00+07:00"}}]
        self.assertEqual(len(private_graph.detect_schedule_conflict([event], busy)), 1)

    def test_conflict_inside_the_request_offers_no_replacement(self):  # F099
        intent = SimpleNamespace(credit_limit=None, used_credits=None, semester=None, events=[],
                                 facts=[AcademicFact(code="IT3011", credits=3), AcademicFact(code="IT3011", credits=4)])
        state = {"pending": {"id": "t", "confirmed": True}}
        answer = StudyProfileTaskMixin().index_document(intent, state, None)
        self.assertEqual(answer.task_status, "needs_information")
        self.assertNotIn("chốt thay thế", answer.answer)
        self.assertFalse(state["pending"].get("graph_conflict"))

    def test_conflict_with_stored_value_still_offers_replacement(self):  # F099
        private_graph.parse_and_index_document({"facts": [{"code": "IT3011", "credits": 3}]})
        intent = SimpleNamespace(credit_limit=None, used_credits=None, semester=None, events=[], facts=[AcademicFact(code="IT3011", credits=4)])
        state = {"pending": {"id": "t", "confirmed": True}}
        answer = StudyProfileTaskMixin().index_document(intent, state, None)
        self.assertEqual(answer.task_status, "awaiting_confirmation")
        self.assertIn("chốt thay thế", answer.answer)


class ProjectChunkCacheTests(unittest.TestCase):  # F063
    def test_documents_are_tokenized_once_until_they_change(self):
        docs = [{"id": "d1", "filename": "a.txt", "content": "Biến đổi Laplace và ví dụ"}]
        project_documents._chunk_cache.clear()
        with patch.object(project_documents, "documents", side_effect=lambda *a, **k: [dict(doc) for doc in docs]), \
             patch.object(project_documents, "_terms", wraps=project_documents._terms) as terms:
            first = project_documents.relevant_chunks("p", "Laplace")
            calls = terms.call_count
            second = project_documents.relevant_chunks("p", "Laplace")
            self.assertEqual(first, second)
            self.assertEqual(terms.call_count - calls, 1)  # only the question
            docs[0]["content"] = "Chuỗi Fourier"
            self.assertEqual(project_documents.relevant_chunks("p", "Fourier")[0][3], "Chuỗi Fourier")
        project_documents._chunk_cache.clear()


if __name__ == "__main__":
    unittest.main()
