import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from mcp_servers.services.study_profile import private_graph as graph
from mcp_servers.services.study_profile import profile_query
from mcp_servers.services.study_profile import course_checks
from app.core.tasks.task_agent import prepare_events
from app.core.clock import LOCAL_TZ
from app.core.tasks.intent_schema import Intent


class PrivateGraphTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = patch.object(graph, "DB_PATH", Path(self.temp.name) / "graph.sqlite3")
        self.db.start()
        self.event = {"id": str(uuid4()), "title": "Toán", "day": "2026-10-26", "start": "06:45:00", "end": "09:20:00", "room": "D3-201", "category": "study", "reminder_minutes": 15, "class_code": "123456", "course_code": "MI1110"}

    def tearDown(self):
        self.db.stop(); self.temp.cleanup()

    def test_missing_prerequisites_are_not_assumed_satisfied(self):
        graph.parse_and_index_document({"facts": [{"code": "IT1110", "credits": 3}]})
        result = course_checks.academic_check([{"course_code": "it1110"}], "20261")
        self.assertTrue(result["missing"])
        self.assertTrue(any('tiên quyết' in item for item in result['missing']))
        self.assertEqual(result['status'], 'insufficient_data')

    def test_passed_prerequisite_and_explicit_no_prerequisite(self):
        graph.parse_and_index_document({"facts": [{"code": "MI1110", "credits": 3, "passed": False}, {"code": "IT1110", "credits": 3, "prerequisites": ["MI1110"]}]})
        self.assertTrue(course_checks.academic_check([{"course_code": "IT1110"}], "20261")["failures"])
        with self.assertRaises(graph.FactConflict):
            graph.parse_and_index_document({"facts": [{"code": "MI1110", "passed": True}]})
        graph.parse_and_index_document({"facts": [{"code": "MI1110", "passed": True}]}, replace_conflicts=True)
        self.assertFalse(course_checks.academic_check([{"course_code": "IT1110"}], "20261")["failures"])
        self.assertTrue(any(edge["relation"] == "TIÊN_QUYẾT_CỦA" for edge in profile_query.query_local_graph()["edges"]))

    def test_credit_limit_and_duplicate_course_counting(self):
        graph.parse_and_index_document({"facts": [{"code": "IT1110", "credits": 3, "prerequisites": []}], "semester": "20261", "used_credits": 20, "credit_limit": 24})
        result = course_checks.academic_check([{"course_code": "IT1110"}, {"course_code": "IT1110"}], "20261")
        self.assertEqual(result["selected_credits"], 3)
        self.assertFalse(result["failures"])
        with self.assertRaises(graph.FactConflict):
            graph.parse_and_index_document({"semester": "20261", "used_credits": 23, "credit_limit": 24})
        graph.parse_and_index_document({"semester": "20261", "used_credits": 23, "credit_limit": 24}, replace_conflicts=True)
        self.assertTrue(course_checks.academic_check([{"course_code": "IT1110"}], "20261")["failures"])

    def test_period_mapping_reads_each_period_and_refuses_periods_outside_the_day(self):
        for block, times in graph.PERIODS.items():
            intent = Intent(action="calendar_add", events=[{"title": "Toán", "day": "2026-10-26", "periods": block, "category": "study"}])
            events, errors = prepare_events(intent, str(uuid4()), datetime.fromisoformat("2026-10-22T10:00:00+07:00"))
            self.assertFalse(errors)
            self.assertEqual((events[0]["start"][:5], events[0]["end"][:5]), times)
        # Any run of periods has the CTT table's times (owner 2026-12-08), evening tiết 13-14 included.
        for periods, times in (("1-2", ("06:45", "08:15")), ("13-14", ("17:45", "19:15"))):
            intent = Intent(action="calendar_add", events=[{"title": "Toán", "day": "2026-10-26", "periods": periods}])
            events, errors = prepare_events(intent, str(uuid4()), datetime.fromisoformat("2026-10-22T10:00:00+07:00"))
            self.assertFalse(errors)
            self.assertEqual((events[0]["start"][:5], events[0]["end"][:5]), times)
        intent = Intent(action="calendar_add", events=[{"title": "Toán", "day": "2026-10-26", "periods": "14-15"}])
        events, errors = prepare_events(intent, str(uuid4()), datetime.now(LOCAL_TZ))
        self.assertFalse(events); self.assertTrue(errors)

    def test_private_appointment_conflicts_with_class_and_adjacent_is_free(self):
        graph.index_event(self.event, "user-confirmed")
        appointment = {**self.event, "id": str(uuid4()), "title": "Đi làm", "start": "08:00:00", "end": "09:00:00", "category": "personal"}
        conflicts = graph.detect_schedule_conflict([appointment])
        self.assertEqual(conflicts[0]["other"], "Toán")
        adjacent = {**appointment, "start": "09:20:00", "end": "09:30:00"}
        self.assertEqual(graph.detect_schedule_conflict([adjacent]), [])
        graph.index_event(appointment, "user-confirmed")
        self.assertTrue(any(edge["relation"] == "TRÙNG_LỊCH_VỚI" for edge in profile_query.query_local_graph()["edges"]))

    def test_weekly_conflict_detected_after_first_occurrence(self):
        repeating = {**self.event, "recurrence": ["RRULE:FREQ=WEEKLY;BYDAY=MO"]}
        graph.index_event(repeating)
        next_week = {**self.event, "id": str(uuid4()), "title": "Họp", "day": "2026-11-02", "start": "08:00:00", "end": "09:00:00"}
        self.assertTrue(graph.detect_schedule_conflict([next_week]))

    def test_actual_google_event_participates_in_conflict_check(self):
        remote = [{"id": "google-existing", "title": "Làm thêm", "start": {"dateTime": "2026-10-26T07:00:00+07:00"}, "end": {"dateTime": "2026-10-26T09:00:00+07:00"}}]
        self.assertTrue(graph.detect_schedule_conflict([self.event], remote))

    def test_retry_does_not_conflict_with_its_own_google_instances(self):
        remote = [{"id": "recurring-instance", "local_id": self.event["id"], "title": self.event["title"], "start": {"dateTime": "2026-10-26T06:45:00+07:00"}, "end": {"dateTime": "2026-10-26T09:20:00+07:00"}}]
        self.assertEqual(graph.detect_schedule_conflict([self.event], remote), [])

    def test_deadline_soon_relation_is_derived(self):
        day = (datetime.now(LOCAL_TZ) + timedelta(days=1)).date().isoformat()
        graph.index_event({**self.event, "day": day, "event_kind": "deadline"})
        self.assertTrue(any(edge["relation"] == "SẮP_ĐẾN_HẠN" for edge in profile_query.query_local_graph()["edges"]))

    def test_a_document_is_written_whole_or_not_at_all_through_one_connection(self):
        """P2: one transaction per document; a failure half-way leaves nothing behind."""
        from unittest.mock import patch
        document = {"facts": [{"code": "IT1110", "credits": 4, "prerequisites": ["MI1110"]},
                              {"code": "IT3080", "credits": 3}]}
        real_edge, calls = graph.edge, []

        def failing_edge(*args, **kwargs):
            calls.append(args)
            if len(calls) == 3:
                raise OSError("disk full")
            return real_edge(*args, **kwargs)
        with patch.object(graph, "edge", failing_edge), self.assertRaises(OSError):
            graph.parse_and_index_document(document)
        self.assertIsNone(graph.node("course:IT1110"))  # was: the first course stayed, half indexed
        opened = []
        real_open = graph.open_db
        with patch.object(graph, "open_db", side_effect=lambda *a, **k: opened.append(1) or real_open(*a, **k)):
            graph.parse_and_index_document(document)
        self.assertEqual(len(opened), 1)  # was: one per node, edge and read
        self.assertEqual(graph.node("course:IT3080")["data"]["credits"], "3")

    def test_reading_the_graph_writes_nothing_and_matches_wildcards_literally(self):
        """P3: the deadline relation is computed when read, and a query's % or _ is a character."""
        import sqlite3
        from contextlib import closing
        day = (datetime.now(LOCAL_TZ) + timedelta(days=1)).date().isoformat()
        graph.index_event({**self.event, "day": day, "event_kind": "deadline"})
        with closing(sqlite3.connect(graph.DB_PATH)) as conn:
            before = conn.execute("SELECT * FROM edges ORDER BY src, relation, dst").fetchall()
        profile_query.query_local_graph()
        profile_query.query_local_graph(self.event["title"])
        with closing(sqlite3.connect(graph.DB_PATH)) as conn:
            self.assertEqual(conn.execute("SELECT * FROM edges ORDER BY src, relation, dst").fetchall(), before)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM edges WHERE relation='SẮP_ĐẾN_HẠN'").fetchone()[0], 0)
        self.assertEqual(profile_query.query_local_graph("%")["nodes"], [])   # was: every node
        self.assertEqual(profile_query.query_local_graph("_")["nodes"], [])


if __name__ == "__main__":
    unittest.main()
