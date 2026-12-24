"""Picking classes from the school's own file: lab rows with a clock in the period cells, days off, "hạn chế" (fewer,
not none), closed classes and other programmes (the 20262 file, 2026-12-24)."""
import pytest

from mcp_servers.services.academic_registration import class_table, timetable

HEADER = ["Kỳ", "Mã_lớp", "Mã_lớp_kèm", "Mã_HP", "Ghi_chú", "Thứ", "Thời_gian", "BĐ", "KT", "Kíp", "Tuần", "SLĐK", "SL_Max",
          "Trạng_thái", "Loại_lớp", "Mã_QL"]
MORNING, LATE_MORNING, AFTERNOON = ("0645-0910", "1", "3", "Sáng"), ("0920-1145", "4", "6", "Sáng"), ("1230-1455", "1", "3", "Chiều")


def row(code, course, day, when, kind="LT+BT", weeks="25-40", status="Đăng ký", program="CT CHUẨN", note="K70", taken="1"):
    return ["20262", code, code, course, note, day, *when, weeks, taken, "50", status, kind, program]


def table(*rows):
    return timetable.rows_from_table([HEADER, *rows])


def plan(courses, rows, wish=""):
    found, notes = class_table.plan_with_wishes(courses, rows, (), class_table.time_wishes(wish))
    return [entry["class_code"] for entry in found["selection"]], notes, found


def test_a_lab_with_a_clock_in_the_period_cells_clashes_with_a_lecture():
    rows = table(row("100001", "AC1000", "2", ("0730-0910", "2", "3", "Sáng")),
                 row("700001", "AC2000", "2", ("0645-0915", "645", "0915", "Sáng"), kind="TN", weeks="30,33"),
                 row("700002", "AC2000", "3", ("0645-0915", "645", "0915", "Sáng"), kind="TN", weeks="30,33"),
                 row("200001", "AC2000", "5", MORNING))
    by_code = {entry["class_code"]: entry for entry in rows}
    assert "periods" not in by_code["700001"]["meetings"][0] and by_code["700001"]["meetings"][0]["clock"] == ["06:45", "09:15"]
    assert class_table.clash(by_code["100001"], by_code["700001"], by_code)
    assert set(plan(["AC1000", "AC2000"], rows)[0]) == {"100001", "700002", "200001"}


@pytest.mark.parametrize("text, expected", [
    ("nghỉ thứ 4", {"avoid": [("T4", None)]}),
    ("nghỉ thứ 2, 4 và 6", {"avoid": [("T2", None), ("T4", None), ("T6", None)]}),
    ("muốn nghỉ sáng thứ 2 và cả ngày thứ 5", {"avoid": [("T2", "S"), ("T5", None)]}),
    ("thứ 7 mình nghỉ", {"avoid": [("T7", None)]}),
    ("thứ 2 không học buổi sáng", {"avoid": [("T2", "S")]}),
    ("mình bận tối thứ 5", {"avoid": [("T5", "T")]}),
    ("chỉ học thứ 2, 3, 4", {"avoid": [("T5", None), ("T6", None), ("T7", None), ("CN", None)]}),
    ("hạn chế học chiều", {"less": [(None, "C")]}),
    ("học chiều càng ít càng tốt", {"less": [(None, "C")]}),
    ("nghỉ thứ 4, học buổi sáng và hạn chế học chiều nhiều nhất có thể",
     {"avoid": [("T4", None)], "less": [(None, "C")], "prefer": "S"}),
    ("tránh sáng thứ 7, học buổi chiều", {"avoid": [("T7", "S")], "prefer": "C"}),
    ("ít ngày đến trường nhất", {"compact": True}),
    ("mình học tài năng, ưu tiên buổi sáng", {"prefer": "S", "own_program": True}),
    ("giúp bạn tối ưu lịch, chọn lớp còn trống sáng thứ 2", {}),
])
def test_wishes(text, expected):
    assert {key: value for key, value in class_table.time_wishes(text).items() if value} == expected


def test_fewer_afternoons_keeps_every_course():
    rows = table(row("100001", "AC1000", "2", AFTERNOON), row("100002", "AC1000", "3", MORNING, taken="40"),
                 row("200001", "AC2000", "4", AFTERNOON))
    codes, notes, _ = plan(["AC1000", "AC2000"], rows, "hạn chế học chiều")
    assert set(codes) == {"100002", "200001"}
    assert any("phương án 1 còn 1 buổi" in note for note in notes)
    codes, notes, _ = plan(["AC1000", "AC2000"], rows, "không học chiều")
    assert codes == ["100002"] and any("«hạn chế học»" in note for note in notes)


def test_fewest_days():
    rows = table(row("100001", "AC1000", "2", MORNING), row("200001", "AC2000", "3", MORNING),
                 row("200002", "AC2000", "2", LATE_MORNING, taken="40"))
    assert set(plan(["AC1000", "AC2000"], rows, "dồn lịch")[0]) == {"100001", "200002"}


def test_a_class_closed_to_registration_is_not_picked():
    rows = table(row("100001", "AC1000", "2", MORNING, status="Kết thúc ĐK"), row("100002", "AC1000", "3", MORNING, taken="40"))
    assert plan(["AC1000"], rows)[0] == ["100002"]
    assert "đã kết thúc đăng ký" in plan(["AC1000"], rows[:1])[1][0]


def test_classes_of_another_programme_only_when_nothing_else_fits():
    rows = table(row("100001", "AC1000", "2", MORNING, program="ELITECH", note="Tài năng-K70"),
                 row("100002", "AC1000", "4", MORNING, taken="40"),
                 row("200001", "AC2000", "5", MORNING, program="ELITECH", note="Tài năng-K70"),
                 row("200002", "AC2000", "6", MORNING, taken="40"))
    assert set(plan(["AC1000", "AC2000"], rows)[0]) == {"100002", "200002"}
    codes, notes, _ = plan(["AC1000", "AC2000"], rows, "nghỉ thứ 4")
    assert set(codes) == {"100001", "200002"} and any("100001 (AC1000, Tài năng-K70) ở phương án" in note for note in notes)
    assert set(plan(["AC1000", "AC2000"], rows, "mình học tài năng")[0]) == {"100001", "200001"}


def test_the_note_says_which_options_hold_a_class_of_another_programme():
    own = {"class_code": "1", "course_code": "IT3160", "program": "ELITECH", "note": "Tài năng"}
    usual = {"class_code": "2", "course_code": "IT3160", "program": "CT CHUẨN", "note": ""}
    everywhere = class_table._own_program_notes([[own], [own]])[0]
    assert "1 (IT3160, Tài năng) ở phương án 1, 2" in everywhere and "Phương án nào cũng có" in everywhere
    assert "Phương án không có lớp như vậy: 2." in class_table._own_program_notes([[own], [usual]])[0]
    assert class_table._own_program_notes([[usual]]) == []
