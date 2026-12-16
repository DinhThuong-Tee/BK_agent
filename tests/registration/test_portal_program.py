"""Chương trình đào tạo đọc từ ctt-sis (StudentProgram.aspx), chỉ đọc, không lưu gì. Dòng và
nhóm theo script chủ dự án gửi ngày 2026-12-09 (bảng có tiêu đề «Mã HP», dòng «Mã loại HP: …» / «Loại HP: …»). Lệnh «/tiendo chương trình» đã bỏ (chủ dự án, 2026-12-11): test gọi thẳng
``portal_program.command_answer``, phần lệnh đó từng chạy."""
from decimal import Decimal
from unittest.mock import patch

import pytest

from app.core.chat import commands
from app.skill_runtime.academic_progress import portal_program
from app.skill_runtime.academic_registration import qldt_portal, sis_pages
from tests.registration.test_portal_marks import Tab, node_count, open_tab


def course(group_code, group, code, name, term, required, credits, letter="", studied="", score=""):
    return {"group_code": group_code, "group_name": group, "code": code, "name": name, "term": term,
            "required": required, "credits_program": credits, "credits_taken": "", "replaces_code": studied,
            "note": "", "letter": letter, "score": score, "faculty": "BGDTC"}


GROUPS = [
    {"level": "code", "code": "7", "text": "Mã loại HP: 7 (Count=1, Tổng TC: 6, Tổng đạt: )"},
    {"level": "type", "code": "7", "text": "Loại HP: Đồ án/Khóa luận Tốt nghiệp (Count=1, Tổng TC: 6, Tổng đạt: )"},
    {"level": "code", "code": "39", "text": "Mã loại HP: 39 (Count=3, Tổng TC: 0, Tổng đạt: 0)"},
    {"level": "type", "code": "39", "text": "Loại HP: Tự chọn GDTC C (Count=3, Tổng TC: 0, Tổng đạt: 0)"},
    {"level": "code", "code": "2", "text": "Mã loại HP: 2 (Count=1, Tổng TC: 3, Tổng đạt: 3)"},
]
RECORDS = [
    course("7", "Đồ án/Khóa luận Tốt nghiệp", "IT4995", "Đồ án tốt nghiệp cử nhân", "8", True, "6"),
    course("39", "Tự chọn GDTC C", "PE2101", "Bóng chuyền 1", "3", False, "0", "D+", "PE2101", "1.5"),
    course("39", "Tự chọn GDTC C", "PE2151", "Erobic", "3", False, "0"),
    course("39", "Tự chọn GDTC C", "PE2201", "Bóng đá 1", "3", False, "0", "F", "PE2201", "0"),
    course("2", None, "MI1114", "Giải tích I", "1", True, "3", "B", "MI1111", "3"),
    course("2", None, "Tổng", "", "", None, ""),
]
READ = {"status": "finished", "records": RECORDS, "groups": GROUPS}


def test_rows_and_groups_are_read_as_the_page_gives_them():
    courses, skipped = portal_program.parse(RECORDS)
    assert len(courses) == 5 and skipped == 1
    assert courses[1].letter == "D+" and courses[1].score == Decimal("1.5") and portal_program.passed(courses[1])
    assert not portal_program.passed(courses[3]), "F is not passed"
    assert courses[4].studied_code == "MI1111" and courses[0].required is True
    found = portal_program.groups(GROUPS)
    assert [(group.code, group.name, group.count) for group in found] == [
        ("7", "Đồ án/Khóa luận Tốt nghiệp", 1), ("39", "Tự chọn GDTC C", 3), ("2", None, 1)]
    assert found[0].credits == Decimal(6) and found[0].earned is None and found[2].earned == Decimal(3)


def test_only_compulsory_courses_not_passed_are_listed():
    courses, skipped = portal_program.parse(RECORDS)
    text = portal_program.render(courses, portal_program.groups(GROUPS), skipped)
    assert "| 7 | Đồ án/Khóa luận Tốt nghiệp | 1 | 0 | 6 | — |" in text
    assert "| 39 | Tự chọn GDTC C | 3 | 1 | 0 | 0 |" in text and "| 2 | Mã loại HP 2 | 1 | 1 | 3 | 3 |" in text
    assert "**Môn bắt buộc chưa đạt** (1 môn)" in text and "| IT4995 | Đồ án tốt nghiệp cử nhân | 8 | 6 |" in text
    assert "| PE2151 |" not in text, "an elective is not called missing"
    assert "MI1114 → MI1111" in text and "1 dòng không có mã học phần" in text
    assert "(trang ghi" not in text


def test_without_the_check_box_no_course_is_called_compulsory():
    records = [{**row, "required": None} for row in RECORDS]
    courses, _ = portal_program.parse(records)
    text = portal_program.render(courses, portal_program.groups(GROUPS))
    assert "**Môn chưa đạt** (3 môn)" in text and "| PE2151 |" in text and "| PE2201 |" in text
    assert "bắt buộc chưa đạt" not in text.lower() and "không đọc được cột «Bắt buộc»" in text


def test_a_group_with_fewer_rows_than_its_count_is_said():
    courses, _ = portal_program.parse(RECORDS[:3])
    text = portal_program.render(courses, portal_program.groups(GROUPS[:4]))
    assert "Tự chọn GDTC C (trang ghi 3, đọc được 2)" in text


@pytest.mark.parametrize("records", [[course("7", "x", "Đồ án", "x", "8", True, "6")], "x"])
def test_a_page_with_no_readable_row_is_not_used(records):
    with pytest.raises(portal_program.PortalData):
        portal_program.parse(records)


@pytest.mark.parametrize("args, program", [("chương trình", True), ("chuong trinh dao tao", True), ("ctđt", True),
                                           ("điểm", False), ("", False), ("lưu điểm", False)])
def test_the_command_words(args, program):
    assert portal_program.asks(args) is program


def test_tiendo_chuong_trinh_is_no_longer_a_command():
    assert commands.parse("/tiendo chương trình") is None


def program():
    text, status = portal_program.command_answer()
    return {"answer": text, "task_status": status}


def test_the_programme_reads_and_saves_nothing():
    before = node_count()
    with patch.object(qldt_portal.portal, "run", return_value=READ) as run:
        result = program()
    assert run.call_args.args[0] == "program"
    assert "**Chương trình đào tạo** (ctt-sis)" in result["answer"] and "| IT4995 |" in result["answer"]
    assert result["task_status"] != "awaiting_confirmation" and node_count() == before


def test_an_unreadable_page_says_why():
    with patch.object(qldt_portal.portal, "run", return_value={"status": "mismatch"}):
        result = program()
    assert "Không thấy bảng chương trình đào tạo" in result["answer"]


# --- the tab (SisPagesMixin._program) ---------------------------------------------------------------------------------

class ProgramTab(Tab):
    def __init__(self, urls, got):
        super().__init__(urls)
        self.got = got

    def evaluate(self, script):
        assert script is sis_pages.PROGRAM_SCRIPT
        return self.got


def test_the_programme_is_read_once_the_student_is_past_the_sign_in():
    tab = ProgramTab(["https://ctt-sis.hust.edu.vn/Account/Login.aspx", "https://ctt-sis.hust.edu.vn/Default.aspx"],
                     {"count": len(RECORDS), "records": RECORDS, "groups": GROUPS})
    with open_tab(tab), patch.object(sis_pages.time, "sleep"):
        result = qldt_portal.QldtPortal()._program(60)
    assert result == READ and tab.url == sis_pages.PROGRAM_URL


def test_a_page_without_the_header_reads_nothing():
    tab = ProgramTab([sis_pages.PROGRAM_URL], {"error": "NO_HEADER", "count": 0, "records": [], "groups": []})
    with open_tab(tab):
        result = qldt_portal.QldtPortal()._program()
    assert result["status"] == "mismatch" and "chương trình đào tạo" in result["message"]
