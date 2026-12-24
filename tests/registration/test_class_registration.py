"""Class registration done by the app (2026-11-16): the semester timetable file, the QLĐT web
table, clash-free class planning, and the portal run that stops only for sign-in and reCAPTCHA.

The portal tests drive a mock of QLĐT (tests/fixtures/qldt_mock.html, built from the school's 2026
registration guide) in headless Chrome; they are skipped when Chrome/Playwright is unavailable.
"""
import io
import tempfile
import unittest
import zipfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app import chat_store
from app.core.tasks import intents as task_intents
from app.core.tasks.task_agent import TaskAgent
from app.core.tasks.intent_schema import Intent
from app.schemas import ChatRequest
from app.skill_runtime.academic_registration import qldt_portal, task_registration
from mcp_servers.services.academic_registration import class_table, timetable
from mcp_servers.services.study_profile import private_graph

MOCK = Path(__file__).resolve().parents[1] / "fixtures" / "qldt_mock.html"
HEADER = ["Kỳ", "Trường_Viện_Khoa", "Mã_lớp", "Mã_lớp_kèm", "Mã_HP", "Tên_HP", "Tên_HP_Tiếng_Anh", "Khối_lượng", "Ghi_chú",
          "Buổi_số", "Thứ", "Thời_gian", "BĐ", "KT", "Kíp", "Tuần", "Phòng", "Cần_TN", "SLĐK", "SL_Max", "Trạng_thái", "Loại_lớp", "Đợt_mở", "Mã_QL"]
SHEET = [
    ["20261", "TDDT", "174410", "174410", "AC2010", "Kỹ thuật lập trình", "Programming Techniques", "2(2-1-0-4)", "nhóm 1-K70S", "1", "2", "0920-1145", "4", "6", "Sáng", "2-9,11-18", "D9-102", "NULL", "70", "70", "Điều chỉnh ĐK", "LT+BT", "AB", "CT CHUẨN"],
    ["20261", "TDDT", "174411", "174411", "AC2010", "Kỹ thuật lập trình", "Programming Techniques", "2(2-1-0-4)", "nhóm 2-K70S", "1", "2", "0645-0910", "1", "3", "Sáng", "2-9,11-18", "D9-103", "NULL", "61", "70", "Điều chỉnh ĐK", "LT+BT", "AB", "CT CHUẨN"],
    ["20261", "TDDT", "174416", "174416", "AC2020", "Đồ họa 2D, 3D", "Computer Graphic", "3(3-1-0-6)", "nhóm 1-K70S", "1", "2", "0645-1005", "1", "4", "Sáng", "2-9,11-18", "D9-302", "NULL", "40", "50", "Điều chỉnh ĐK", "LT+BT", "AB", "CT CHUẨN"],
    ["20261", "TDDT", "174417", "174417", "AC2020", "Đồ họa 2D, 3D", "Computer Graphic", "3(3-1-0-6)", "nhóm 2-K70S", "1", "3", "0645-1005", "1", "4", "Sáng", "2-9,11-18", "D9-202", "NULL", "42", "50", "Điều chỉnh ĐK", "LT+BT", "AB", "CT CHUẨN"],
    ["20261", "TDDT", "174417", "174417", "AC2020", "Đồ họa 2D, 3D", "Computer Graphic", "3(3-1-0-6)", "nhóm 2-K70S", "2", "6", "0920-1145", "4", "6", "Sáng", "2-9,11-18", "D9-103", "NULL", "42", "50", "Điều chỉnh ĐK", "LT+BT", "AB", "CT CHUẨN"],
    ["20261", "DIEN", "162559", "162559", "EE6868", "Động cơ điện", "Electric motors", "3(3-0-1-6)", "KSCS", "1", "5", "1500-1730", "4", "6", "Chiều", "2-9,11-19", "D4-104", "TN", "0", "80", "Điều chỉnh ĐK", "LT+BT", "AB", "CT CHUẨN"],
    ["20261", "DIEN", "760816", "162559", "EE6868", "Động cơ điện", "Electric motors", "3(3-0-1-6)", "N25", "1", "4", "0800-1000", "2", "3", "Sáng", "8,14", "D8-902", "NULL", "0", "15", "Điều chỉnh ĐK", "TN", "AB", "CT CHUẨN"],
]
# Same time as 162559: the portal mock answers ticking both with "Trùng thời khoá biểu".
CLASH_ROW = ["20261", "SOICT", "162558", "162558", "IT3083", "Lập trình mạng", "Network programming", "3(3-0-1-6)", "KSCS", "1", "5", "1500-1730", "4", "6", "Chiều", "2-9,11-19", "D9-401", "NULL", "10", "80", "Điều chỉnh ĐK", "LT+BT", "AB", "CT CHUẨN"]


def xlsx(rows):
    """A minimal .xlsx with inline strings (what the reader must handle without openpyxl)."""
    def column(index):
        name = ""
        index += 1
        while index:
            index, rest = divmod(index - 1, 26)
            name = chr(65 + rest) + name
        return name
    sheet_rows = "".join(
        f'<row r="{r + 1}">' + "".join(f'<c r="{column(c)}{r + 1}" t="inlineStr"><is><t>{value}</t></is></c>' for c, value in enumerate(row)) + "</row>"
        for r, row in enumerate(rows))
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as book:
        book.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets><sheet name="TKB" sheetId="1" r:id="rId1"/></sheets></workbook>')
        book.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                      '<Relationship Id="rId1" Target="worksheets/sheet1.xml" Type="worksheet"/></Relationships>')
        book.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{main}"><sheetData>{sheet_rows}</sheetData></worksheet>')
    return buffer.getvalue()


class TimetableTests(unittest.TestCase):
    def test_xlsx_rows_group_meetings_by_class(self):
        rows = {row["class_code"]: row for row in timetable.rows_from_table(timetable.read_xlsx(xlsx([["THỜI KHÓA BIỂU KỲ 20261"], HEADER, *SHEET])))}
        self.assertEqual(len(rows), 6)
        graphics = rows["174417"]
        self.assertEqual([class_table.meeting_text(meeting) for meeting in graphics["meetings"]],
                         ["T3 sáng tiết 1-4 tuần 2-9,11-18", "T6 sáng tiết 4-6 tuần 2-9,11-18"])
        self.assertEqual((graphics["registered"], graphics["capacity"], graphics["kind"], graphics["term"]), (42, 50, "LT+BT", "20261"))
        self.assertTrue(rows["162559"]["needs_tn"])
        self.assertEqual(rows["760816"]["companion"], "162559")
        self.assertEqual(rows["162559"]["meetings"][0]["clock"], ["15:00", "17:30"])

    def test_rows_pasted_from_excel_are_read_by_header(self):
        text = "\n".join("\t".join(row) for row in [HEADER, *SHEET])
        self.assertEqual([row["class_code"] for row in class_table.parse(text)], ["174410", "174411", "174416", "174417", "162559", "760816"])

    def test_newest_file_in_folder_is_used(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "tkb.xlsx").write_bytes(xlsx([HEADER, *SHEET]))
            rows, name = timetable.load(Path(folder))
        self.assertEqual((len(rows), name), (6, "tkb.xlsx"))

    def test_the_semester_asked_picks_its_file_not_the_newest(self):
        """R3: a newer file of another semester must not be used."""
        import os
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "tkb.xlsx").write_bytes(xlsx([HEADER, *SHEET]))  # its Kỳ column says 20261
            older = Path(folder, "tkb.xlsx").stat().st_mtime
            Path(folder, "TKB_20252.csv").write_text("\n".join(",".join(cell for cell in row if "," not in cell)
                                                               for row in [["THỜI KHÓA BIỂU"]]), encoding="utf-8")
            os.utime(Path(folder, "TKB_20252.csv"), (older + 60, older + 60))  # newer, other semester
            self.assertEqual(timetable.load(Path(folder), "20261")[1], "tkb.xlsx")
            self.assertEqual(timetable.load(Path(folder), "2026.1")[1], "tkb.xlsx")
            self.assertEqual(timetable.load(Path(folder))[1], "TKB_20252.csv")  # no semester: newest, as before
            self.assertEqual(timetable.load(Path(folder), "20271"), ([], None))
            note = timetable.missing_term_note("20271", Path(folder))
            self.assertIn("Chưa có thời khóa biểu kỳ 20271", note)
            self.assertIn("20252, 20261", note)
            self.assertIsNone(timetable.missing_term_note("20261", Path(folder)))


class PlanTests(unittest.TestCase):
    table = timetable.rows_from_table([HEADER, *SHEET])

    def test_plan_skips_full_classes_and_avoids_clashes(self):
        plan = class_table.plan_classes(["AC2010", "AC2020"], self.table)
        # 174410 is full (70/70); 174411 (T2 tiết 1-3) clashes with 174416 (T2 tiết 1-4).
        self.assertEqual([row["class_code"] for row in plan["selection"]], ["174411", "174417"])
        self.assertEqual(plan["problems"], [])

    def test_plan_adds_the_required_tn_class(self):
        plan = class_table.plan_classes(["EE6868"], self.table)
        self.assertEqual([(row["class_code"], row["kind"]) for row in plan["selection"]], [("760816", "TN"), ("162559", "LT+BT")])

    def test_plan_reports_courses_missing_from_timetable(self):
        plan = class_table.plan_classes(["IT9999"], self.table)
        self.assertEqual(plan["selection"], [])
        self.assertIn("IT9999: không có trong thời khóa biểu.", plan["problems"])

    def test_cohort_prefers_classes_naming_it(self):
        plan = class_table.plan_classes(["AC2020"], self.table, ["K70S"])
        self.assertEqual(plan["selection"][0]["note"].endswith("K70S"), True)


def chrome_available():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as playwright:
            playwright.chromium.launch(channel="chrome", headless=True).close()
        return True
    except Exception:
        return False


CHROME = chrome_available()


@unittest.skipUnless(CHROME, "Chrome/Playwright not available")
class PortalChatTests(unittest.TestCase):
    """The whole chat flow against the QLĐT mock: preview → chốt → tick → reCAPTCHA → results."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.mock_portal = qldt_portal.QldtPortal(start_url=MOCK.as_uri(), profile=root / "profile", headless=True, timeout_ms=3000)
        self.patches = [patch.object(chat_store, "DB_PATH", root / "chat.sqlite3"),
                        patch.object(chat_store, "postgres_url", return_value=""),
                        patch.object(private_graph, "DB_PATH", root / "graph.sqlite3"),
                        patch.object(timetable, "FOLDER", root / "tkb"),
                        patch.object(task_registration, "portal", self.mock_portal),
                        patch("app.core.tasks.task_agent.now_local", return_value=datetime.fromisoformat("2026-10-22T10:00:00+07:00"))]
        for item in self.patches:
            item.start()
        (root / "tkb").mkdir()
        (root / "tkb" / "tkb-20261.xlsx").write_bytes(xlsx([HEADER, *SHEET]))
        self.session = uuid4()
        self.agent = TaskAgent()

    def tearDown(self):
        self.mock_portal.close()
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def ask(self, intent, text):
        pending = chat_store.get_state(str(self.session)).get("pending")
        draft_id = pending["id"] if intent.get("action") == "confirm" and pending else None
        with patch.object(task_intents, "extract", return_value=Intent.model_validate(intent)):
            return self.agent.handle(ChatRequest(question=text, session_id=self.session, request_id=uuid4(), draft_id=draft_id))

    def tick_recaptcha(self):
        self.mock_portal.executor.submit(lambda: self.mock_portal.page.get_by_label("Tôi không phải là người máy").check()).result()

    def test_course_codes_to_registered_classes(self):
        result = self.ask({"action": "class_register", "registrations": [{"course_code": "EE6868"}]}, "Đăng ký lớp cho EE6868")
        self.assertEqual(result.task_status, "awaiting_confirmation", result.answer)
        self.assertIn("| 760816 | EE6868 | TN |", result.answer)
        result = self.ask({"action": "confirm"}, "Chốt")
        self.assertEqual(result.task_status, "waiting", result.answer)
        self.assertIn("Tôi không phải là người máy", result.answer)
        result = self.ask({"action": "resume"}, "Tiếp tục")  # reCAPTCHA not ticked yet: nothing is sent
        self.assertEqual(result.task_status, "waiting")
        self.tick_recaptcha()
        result = self.ask({"action": "resume"}, "Tiếp tục")
        self.assertEqual(result.task_status, "done", result.answer)
        self.assertIn("760816 (EE6868): đăng ký thành công", result.answer)
        self.assertIn("162559 (EE6868): đăng ký thành công", result.answer)
        self.assertIsNone(chat_store.get_state(str(self.session))["pending"])

    def test_portal_clash_notice_skips_that_class_and_keeps_the_others(self):
        # REG-08: the class the portal refuses is left out, the other one goes on; the student sees which one
        # before ticking reCAPTCHA and can still stop.
        (Path(self.temp.name) / "tkb" / "tkb-20261.xlsx").write_bytes(xlsx([HEADER, *SHEET, CLASH_ROW]))
        draft = self.ask({"action": "class_register", "registrations": [{"class_code": "162559"}, {"class_code": "162558"}]}, "Đăng ký lớp 162559 và 162558")
        self.assertEqual(draft.task_status, "awaiting_confirmation", draft.answer)
        result = self.ask({"action": "confirm"}, "Chốt")
        self.assertEqual(result.task_status, "waiting", result.answer)
        self.assertIn("các lớp 162559 trên cổng", result.answer)
        self.assertIn("162558: cổng báo khi tích: Trùng thời khoá biểu", result.answer)
        self.assertIn("KHÔNG được gửi", result.answer)
        self.tick_recaptcha()
        result = self.ask({"action": "resume"}, "Tiếp tục")
        self.assertEqual(result.task_status, "partial", result.answer)
        self.assertIn("162559 (EE6868): đăng ký thành công", result.answer)
        self.assertIn("Không gửi (không tích được trên cổng):", result.answer)

    def test_cancel_marks_and_sends_after_recaptcha(self):
        self.ask({"action": "class_register", "registration_operation": "cancel", "registrations": [{"class_code": "100001"}]}, "Hủy lớp 100001")
        result = self.ask({"action": "confirm"}, "Chốt")
        self.assertEqual(result.task_status, "waiting", result.answer)
        self.tick_recaptcha()
        result = self.ask({"action": "resume"}, "Tiếp tục")
        self.assertIn("100001: đã hủy", result.answer)

    def test_cancel_without_a_visible_result_is_not_reported_as_cancelled(self):
        # Plan item R1: a class missing from a result table that never appeared is not proof of cancellation.
        self.mock_portal.start_url = MOCK.as_uri() + "?silent=1"
        self.ask({"action": "class_register", "registration_operation": "cancel", "registrations": [{"class_code": "100001"}]}, "Hủy lớp 100001")
        result = self.ask({"action": "confirm"}, "Chốt")
        self.assertEqual(result.task_status, "waiting", result.answer)
        self.tick_recaptcha()
        result = self.ask({"action": "resume"}, "Tiếp tục")
        self.assertNotIn("đã hủy", result.answer)
        self.assertIn("100001: chưa đọc được kết quả", result.answer)

    def test_wrong_term_stops_before_ticking(self):
        self.mock_portal.start_url = MOCK.as_uri() + "?term=20251"
        self.ask({"action": "class_register", "registrations": [{"class_code": "174411"}]}, "Đăng ký lớp 174411")
        result = self.ask({"action": "confirm"}, "Chốt")
        self.assertIn("Cổng đang mở đăng ký kỳ 20251", result.answer)

    def test_sign_in_page_asks_the_student_to_log_in(self):
        self.mock_portal.start_url = MOCK.as_uri() + "?login=1"
        self.ask({"action": "class_register", "registrations": [{"class_code": "174411"}]}, "Đăng ký lớp 174411")
        result = self.ask({"action": "confirm"}, "Chốt")
        self.assertEqual(result.task_status, "authentication_required")
        self.assertIn("Office 365", result.answer)


class ChatWithoutPortalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.patches = [patch.object(chat_store, "DB_PATH", root / "chat.sqlite3"),
                        patch.object(chat_store, "postgres_url", return_value=""),
                        patch.object(private_graph, "DB_PATH", root / "graph.sqlite3"),
                        patch.object(timetable, "FOLDER", root / "tkb"),
                        patch.object(task_registration.portal, "run", side_effect=AssertionError("portal needs 'chốt'")),
                        patch("app.core.tasks.task_agent.now_local", return_value=datetime.fromisoformat("2026-10-22T10:00:00+07:00"))]
        for item in self.patches:
            item.start()
        self.session = uuid4()
        self.agent = TaskAgent()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def ask(self, intent, text):
        with patch.object(task_intents, "extract", return_value=Intent.model_validate(intent)):
            return self.agent.handle(ChatRequest(question=text, session_id=self.session, request_id=uuid4()))

    def test_course_codes_without_timetable_ask_for_it(self):
        result = self.ask({"action": "class_register", "registrations": [{"course_code": "AC2010"}]}, "Đăng ký lớp cho AC2010")
        self.assertEqual(result.task_status, "needs_information")
        self.assertIn("gửi vào khung chat", result.answer)
        self.assertNotIn("data/tkb", result.answer)

    def test_pasted_timetable_rows_plan_with_cohort(self):
        text = "Đăng ký lớp cho AC2020, mình K70S\n" + "\n".join("\t".join(row) for row in [HEADER, *SHEET])
        request = {"action": "class_register", "registrations": [{"course_code": "AC2020"}]}
        result = self.ask(request, text)
        # Both AC2020 classes name K70S: two numbered options (skill_specs 7.2 step 6), more free seats first.
        self.assertEqual(result.task_status, "needs_information", result.answer)
        card = next(action for action in result.actions if action["type"] == "timetable_options")
        self.assertEqual([option["class_codes"] for option in card["options"]], [["174416"], ["174417"]])
        self.assertIn("phương án 1 hay 2", result.answer)
        result = self.ask(request, "Phương án 1")
        self.assertEqual(result.task_status, "awaiting_confirmation", result.answer)
        self.assertIn("| 174416 | AC2020 | LT+BT |", result.answer)
        self.assertIn("nhóm 1-K70S", result.answer)
        self.assertNotIn("174417", result.answer)


if __name__ == "__main__":
    unittest.main()
