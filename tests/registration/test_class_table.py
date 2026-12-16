"""The QLĐT web class table ("Bước 1: Chọn lớp", copied or photographed) and checks on a selection."""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app import chat_store
from app.core.tasks import intents as task_intents
from app.core.tasks.task_agent import TaskAgent
from app.core.tasks.intent_schema import Intent
from app.schemas import ChatRequest
from mcp_servers.services.academic_registration import class_table
from mcp_servers.services.study_profile import private_graph

# Copied from the portal table (tab-separated); FL1134 has two meetings whose cells span lines.
TABLE = """Mã học phần: EE6868 Tên học phần: Động cơ điện và điều khiển Khối lượng: 3(3-0-1-6) Trạng thái: Chưa học
1\t162559\tKSCS - Cơ điện tử-C\tEE6868 - Động cơ điện và điều khiển\tLT+BT (Offline)\t\t3\tT5 (C)\tTiết 4-6\t2-9,11-19\tD4-104\tĐK điều chỉnh\tChưa chọn\t0/80
2\t760816\tN25\tEE6868 - Động cơ điện và điều khiển\tTN (Offline)\t\t\tT4 (S)\t08:00-10:00\t8,14\tD8-902\tĐK điều chỉnh\tChưa chọn\t0/15
3\t760814\tN23\tEE6868 - Động cơ điện và điều khiển\tTN (Offline)\t\t\tT3 (S)\t08:00-10:00\t8,14\tD8-902\tĐK điều chỉnh\tChưa chọn\t15/15
Mã học phần: FL1134 Tên học phần: Tiếng Anh cơ sở 4
1\t166087\t\tFL1134 - Tiếng Anh cơ sở 4\tLT+BT (Offline)\t\t4\tT3 (S)
T6 (C)\tTiết 5-6
Tiết 1-2\t5-20
5-20\tD4-301
D4-301\tĐK điều chỉnh\tChưa chọn\t3/30
Mã học phần: IT3083 Tên học phần: Mạng máy tính
1\t162558\tKSCS\tIT3083 - Mạng máy tính\tLT+BT (Offline)\t\t2\tT5 (C)\tTiết 5-6\t2-9\tD4-104\tĐK điều chỉnh\tChưa chọn\t1/70"""


class ClassTableTests(unittest.TestCase):
    def setUp(self):
        self.rows = {row["class_code"]: row for row in class_table.parse(TABLE)}

    def test_rows_follow_portal_columns(self):
        self.assertEqual(list(self.rows), ["162559", "760816", "760814", "166087", "162558"])
        self.assertEqual(self.rows["162559"], {
            "class_code": "162559", "course_code": "EE6868", "kind": "LT+BT", "registered": 0, "capacity": 80,
            "meetings": [{"weekday": "T5", "session": "C", "periods": [4, 6], "weeks": [*range(2, 10), *range(11, 20)]}]})
        self.assertEqual(self.rows["760816"]["meetings"][0]["clock"], ["08:00", "10:00"])
        self.assertEqual(self.rows["760816"]["meetings"][0]["weeks"], [8, 14])

    def test_meetings_split_over_lines_are_paired_in_order(self):
        meetings = self.rows["166087"]["meetings"]
        self.assertEqual([class_table.meeting_text(meeting) for meeting in meetings],
                         ["T3 sáng tiết 5-6 tuần 5-20", "T6 chiều tiết 1-2 tuần 5-20"])

    def test_selection_warnings(self):
        table = list(self.rows.values())
        warnings = class_table.check_selection([{"class_code": "162559"}, {"class_code": "162558"}, {"class_code": "760814"}], table)
        self.assertEqual(warnings, ["760814: lớp đã đủ chỗ (15/15).", "Trùng lịch: 162559 và 162558."])
        self.assertEqual(class_table.check_selection([{"class_code": "162559"}], table),
                         ["EE6868: học phần có lớp TN; cần chọn một lớp TN (chọn lớp TN trước, rồi lớp LT+BT/BT)."])
        self.assertEqual(class_table.check_selection([{"class_code": "760816"}, {"class_code": "162559"}], table), [])
        self.assertEqual(class_table.check_selection([{"class_code": "999999"}], table),
                         ["999999: không có trong bảng lớp đã gửi; kiểm tra lại mã trên cổng."])
        self.assertIn("162559: bảng ghi học phần EE6868, không phải IT3083.",
                      class_table.check_selection([{"class_code": "162559", "course_code": "IT3083"}], table))

    def test_clash_needs_same_session_overlapping_periods_and_weeks(self):
        def row(code, weekday, session, periods, weeks):
            return {"class_code": code, "course_code": "X" + code, "kind": "LT+BT",
                    "meetings": [{"weekday": weekday, "session": session, "periods": periods, "weeks": weeks}]}
        base = row("1", "T2", "S", [1, 3], [1, 2])
        for other, clash in ((row("2", "T2", "S", [3, 4], [2]), True), (row("3", "T2", "C", [1, 3], [1]), False),
                             (row("4", "T2", "S", [4, 6], [1]), False), (row("5", "T2", "S", [1, 3], [3]), False),
                             (row("6", "T3", "S", [1, 3], [1]), False)):
            with self.subTest(other=other["class_code"]):
                found = class_table.check_selection([{"class_code": "1"}, {"class_code": other["class_code"]}], [base, other])
                self.assertEqual(bool(found), clash)

    def test_lt_and_bt_split_needs_only_bt(self):
        table = [{"class_code": "100001", "course_code": "MI1111", "kind": "LT", "meetings": []},
                 {"class_code": "100002", "course_code": "MI1111", "kind": "BT", "meetings": []}]
        self.assertEqual(class_table.check_selection([{"class_code": "100001"}], table),
                         ["MI1111: chưa có lớp LT+BT hoặc BT.", "MI1111: lớp LT và BT tách riêng; chỉ cần chọn lớp BT."])
        self.assertEqual(class_table.check_selection([{"class_code": "100002"}], table), [])

    def test_text_without_class_rows_gives_nothing(self):
        self.assertEqual(class_table.parse("Đăng ký lớp 123456 giúp mình"), [])
        self.assertEqual(class_table.parse("Đăng ký lớp 162559 học phần EE6868"), [])


if __name__ == "__main__":
    unittest.main()
