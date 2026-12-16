"""Group A fixes of the skills review (2026-12-08): a period row against a clock row, meetings without a readable
time, week lists not paired with the weekdays, a credit limit that could not be checked, and clashes with classes
the chat registered before."""
from unittest.mock import patch

from app.skill_runtime.academic_registration import task_registration
from mcp_servers.services.academic_registration import class_table
from mcp_servers.services.study_profile import course_checks, private_graph
from tests.registration.test_registration_draft_checks import agent  # noqa: F401 - fixture


def row(code, *meetings, course=None, kind="LT+BT"):
    return {"class_code": code, "course_code": course or "X" + code, "kind": kind, "meetings": list(meetings)}


# A2: a period row against a clock row --------------------------------------------------------------------------

def test_a_period_row_against_a_clock_row_is_compared_through_the_period_times():
    afternoon = row("1", {"weekday": "T5", "session": "C", "periods": [4, 6]})          # tiết 10-12: 15:05–17:30
    clock_late = row("2", {"weekday": "T5", "session": "C", "clock": ["16:00", "17:00"]})
    clock_morning = row("3", {"weekday": "T5", "session": "S", "clock": ["08:00", "10:00"]})
    table = [afternoon, clock_late, clock_morning]
    assert class_table.check_selection([{"class_code": "1"}, {"class_code": "2"}], table) == ["Trùng lịch: 1 và 2."]
    assert class_table.check_selection([{"class_code": "1"}, {"class_code": "3"}], table) == []


def test_a_partial_period_block_is_read_through_each_period_time():
    # Each period has its own time (CTT table, owner 2026-12-08): tiết 5-6 = 10:15–11:45.
    partial = row("1", {"weekday": "T2", "session": "S", "periods": [5, 6]})
    clash = row("2", {"weekday": "T2", "session": "S", "clock": ["10:00", "10:30"]})
    before = row("3", {"weekday": "T2", "session": "S", "clock": ["09:30", "10:15"]})
    table = [partial, clash, before]
    assert class_table.check_selection([{"class_code": "1"}, {"class_code": "2"}], table) == ["Trùng lịch: 1 và 2."]
    assert class_table.check_selection([{"class_code": "1"}, {"class_code": "3"}], table) == []


def test_a_meeting_of_unknown_session_against_a_clock_row_is_a_possible_clash():
    unknown = row("1", {"weekday": "T2", "periods": [5, 6]})
    clock = row("2", {"weekday": "T2", "session": "S", "clock": ["09:30", "10:15"]})
    found = class_table.check_selection([{"class_code": "1"}, {"class_code": "2"}], [unknown, clock])
    assert len(found) == 1 and found[0].startswith("Có thể trùng lịch: 1 và 2")
    assert not class_table.clash(unknown, clock, {})  # planning keeps the combination


def test_a_meeting_without_a_readable_time_is_said():
    rows = {item["class_code"]: item for item in class_table.parse(
        "1\t162559\t\tEE6868 - Động cơ\tLT+BT (Offline)\t\t3\tT5 (C)\t\t2-9\tD4-104\t0/80")}
    assert rows["162559"]["issues"]
    warnings = class_table.check_selection([{"class_code": "162559"}], list(rows.values()))
    assert any("không đọc được tiết hay giờ" in warning for warning in warnings)


def test_week_lists_not_matching_the_weekdays_are_not_shifted():
    text = ("1\t166087\t\tFL1134 - Tiếng Anh\tLT+BT (Offline)\t\t4\tT3 (S)\n"
            "T6 (C)\tTiết 5-6\nTiết 1-2\t5-20\nD4-301\tĐK điều chỉnh\tChưa chọn\t3/30")
    [parsed] = class_table.parse(text)
    assert all("weeks" not in meeting for meeting in parsed["meetings"])
    assert any("không khớp số buổi" in issue for issue in parsed["issues"])


# A3: classes registered before ---------------------------------------------------------------------------------

def test_the_selection_is_checked_against_classes_already_registered():
    new = row("1", {"weekday": "T2", "session": "S", "periods": [1, 3], "weeks": [2, 3]})
    old = row("9", {"weekday": "T2", "session": "S", "periods": [2, 3], "weeks": [3]})
    found = class_table.check_selection([{"class_code": "1"}], [new], registered=[old])
    assert found == ["Trùng lịch với lớp đã đăng ký: 1 và 9."]


def test_registered_rows_keep_the_term():
    state = {}
    table = [row("700001", {"weekday": "T2", "session": "S", "periods": [1, 3]})]
    task_registration.remember_registered(state, [{"code": "700001", "status": "registered"}],
                                          [{"class_code": "700001"}], table, "20261")
    assert [item["class_code"] for item in task_registration.registered_rows(state, "20261")] == ["700001"]
    assert task_registration.registered_rows(state, "20262") == []


# A4: a credit limit that could not be checked -------------------------------------------------------------------

def test_an_unknown_term_says_the_saved_limit_was_not_checked():
    private_graph.parse_and_index_document({"facts": [{"code": "IT1110", "credits": 4, "prerequisites": []}],
                                           "events": [], "semester": "20261", "credit_limit": 3, "used_credits": 0})
    report = course_checks.academic_check([{"course_code": "IT1110"}], None)
    assert report["credit_limit_exceeded"] is False
    assert "chưa biết học kỳ" in report["credit_limit_note"]
    notes, over = task_registration.profile_report(["IT1110"], None)
    assert not over and any("chưa biết học kỳ" in note for note in notes)


def test_a_course_without_credits_makes_the_limit_partial():
    private_graph.parse_and_index_document({"facts": [{"code": "IT1110", "credits": 2, "prerequisites": []},
                                                      {"code": "IT2000", "prerequisites": []}],
                                           "events": [], "semester": "20261", "credit_limit": 20, "used_credits": 0})
    report = course_checks.academic_check([{"course_code": "IT1110"}, {"course_code": "IT2000"}], "20261")
    assert not report["credit_limit_exceeded"]
    assert "IT2000" in report["credit_limit_note"] and "có thể vượt" in report["credit_limit_note"]


def test_a_fully_checked_limit_adds_no_note():
    private_graph.parse_and_index_document({"facts": [{"code": "IT1110", "credits": 2, "prerequisites": []}],
                                           "events": [], "semester": "20261", "credit_limit": 20, "used_credits": 0})
    assert course_checks.academic_check([{"course_code": "IT1110"}], "20261")["credit_limit_note"] is None


def test_the_draft_says_the_limit_was_not_checked(agent):  # noqa: F811 - fixture
    report = {"missing": [], "failures": [], "credit_limit_exceeded": False,
              "credit_limit_note": "chưa biết học kỳ nên chưa kiểm tra được giới hạn tín chỉ đã lưu trong hồ sơ"}
    with patch.object(course_checks, "academic_check", return_value=report):
        result = agent({"action": "class_register", "semester": "20261", "registrations": [{"class_code": "174410"}]})
    assert result.task_status == "awaiting_confirmation", result.answer
    assert "chưa kiểm tra được giới hạn tín chỉ" in result.answer
