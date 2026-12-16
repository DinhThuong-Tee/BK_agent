"""Course registration on ctt-sis "Đăng ký học phần" (owner's request 2026-12-15): the page driver against a fake tab
(tests/registration/sis_fake.py), and the draft → «Cho phép một lần» → portal flow of the TaskAgent mixin with a
stand-in portal. No browser, no network."""
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.agent import confirmations
from app.core.tasks.intent_schema import Intent
from app.skill_runtime.academic_registration import sis_courses, task_courses, task_registration
from app.skill_runtime.academic_registration.sis_courses import SisCoursesMixin
from app.skill_runtime.academic_registration.sis_pages import SisPagesMixin
from tests.registration.sis_fake import Browser, FakeSisTab

ROW = {"code": "MI1114", "name": "Giải tích II", "date": "01/12/2026", "status": "Đăng ký thành công", "credits": "3"}


class Portal(SisPagesMixin, SisCoursesMixin):
    timeout_ms = 1000

    def __init__(self, tab, holding=False):
        self.browser, self.holding, self.dropped = Browser(tab), holding, False

    def _browser_page(self):
        return self.browser

    def _drop_browser(self):
        self.dropped = True


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(sis_courses, "SETTLE_SECONDS", 0.05)


def drive(tab, codes, operation="register", term="20262", allowed=(), portal=None, **wait):
    portal = portal or Portal(tab)
    return portal._sis_courses(codes, operation, term, allowed, **wait)


# --- the page ---------------------------------------------------------------------------------
def test_courses_are_added_one_by_one_then_sent_once():
    tab = FakeSisTab()
    result = drive(tab, ["IT3080", "IT3090"])
    assert tab.clicks == ["Đăng ký", "Đăng ký", "Gửi đăng ký"] and tab.submissions == [["IT3080", "IT3090"]]
    assert result["status"] == "finished" and result["sent"] is True and result["term"] == "20262"
    assert [(row["code"], row["status"], row["portal_status"]) for row in result["results"]] == [
        ("IT3080", "in_table", "Đăng ký thành công"), ("IT3090", "in_table", "Đăng ký thành công")]
    assert "Gửi đăng ký thành công" in result["notices"] and tab.closed


def test_a_table_with_another_course_stops_before_anything_is_typed():
    tab = FakeSisTab(rows=[ROW])
    result = drive(tab, ["IT3080"])
    assert result["status"] == "table_review" and result["codes"] == ["MI1114"]
    assert [row["code"] for row in result["rows"]] == ["MI1114"]
    assert tab.clicks == [] and tab.field == "" and tab.submissions == []
    # Once the student has seen that table and confirmed again, the same course rides along.
    result = drive(tab, ["IT3080"], allowed=["MI1114"])
    assert result["status"] == "finished" and tab.submissions == [["MI1114", "IT3080"]]


def test_outside_the_registration_period_nothing_is_touched():
    tab = FakeSisTab(open_=False)
    result = drive(tab, ["IT3080"])
    assert result == {"status": "closed", "term": "20262",
                      "message": "không phải thời điểm đăng ký môn học của học kỳ 20262"}
    assert tab.clicks == []


def test_another_term_on_the_page_is_never_changed():
    tab = FakeSisTab(term="20263")
    assert drive(tab, ["IT3080"], term="20262") == {"status": "wrong_term", "term": "20263"}
    assert tab.clicks == []


def test_without_the_sign_in_the_tab_is_left_open_for_the_student():
    tab = FakeSisTab(signed_in=False)
    assert drive(tab, ["IT3080"]) == {"status": "authentication_required"}
    assert tab.front and not tab.closed and tab.clicks == []


def test_a_course_the_page_refuses_is_reported_with_its_alert_and_nothing_is_sent_alone():
    tab = FakeSisTab(refuse={"XX1000": "Học phần XX1000 không có trong chương trình đào tạo"})
    result = drive(tab, ["XX1000"])
    assert tab.submissions == [] and result["sent"] is False
    assert result["results"] == [{"code": "XX1000", "status": "not_added", "portal_status": ""}]
    assert "Học phần XX1000 không có trong chương trình đào tạo" in result["notices"]
    assert tab.dialogs[0].accepted  # an alert is closed, not left blocking the page


def test_a_course_already_in_the_table_is_not_added_again():
    tab = FakeSisTab(rows=[ROW])
    result = drive(tab, ["MI1114"])
    assert tab.clicks == [] and result["results"][0]["status"] == "already_in_table"


def test_dropping_ticks_the_rows_deletes_them_and_sends_the_rest():
    other = {**ROW, "code": "IT3080"}
    tab = FakeSisTab(rows=[ROW, other])
    assert drive(tab, ["MI1114"], "cancel")["status"] == "table_review"  # IT3080 would be sent again
    result = drive(tab, ["MI1114"], "cancel", allowed=["IT3080", "MI1114"])
    assert tab.clicks == ["Xóa các HP chọn", "Gửi đăng ký"] and tab.submissions == [["IT3080"]]
    assert result["results"] == [{"code": "MI1114", "status": "removed", "portal_status": ""}]
    assert tab.dialogs[0].accepted


def test_dropping_a_course_that_is_not_in_the_table_touches_nothing():
    tab = FakeSisTab()
    result = drive(tab, ["MI1114"], "cancel")
    assert tab.clicks == [] and result["results"][0]["status"] == "not_in_table"


def test_after_the_sign_in_the_run_goes_on_by_itself_and_closes_the_window():
    tab = FakeSisTab(signed_in=False, sign_in_after=2)
    portal = Portal(tab)
    result = drive(tab, ["IT3080"], portal=portal, wait_for_sign_in=30)
    assert tab.front and result["status"] == "finished" and tab.submissions == [["IT3080"]]
    assert tab.closed and portal.dropped


def test_a_sign_in_not_done_in_time_leaves_the_window_open():
    tab = FakeSisTab(signed_in=False)
    portal = Portal(tab)
    assert drive(tab, ["IT3080"], portal=portal, wait_for_sign_in=0.01) == {"status": "authentication_required"}
    assert not tab.closed and not portal.dropped


def test_dừng_while_waiting_for_the_sign_in_closes_the_window_untouched():
    tab = FakeSisTab(signed_in=False)
    portal = Portal(tab)
    result = drive(tab, ["IT3080"], portal=portal, wait_for_sign_in=30, should_stop=lambda: True)
    assert result == {"status": "stopped"} and tab.clicks == [] and portal.dropped


def test_a_button_not_found_once_stops_closes_the_window_and_says_how_many():
    tab = FakeSisTab(buttons=0)
    portal = Portal(tab)
    result = drive(tab, ["IT3080"], portal=portal)
    assert result["status"] == "mismatch" and "nút “Đăng ký”" in result["message"] and "(thấy 0)" in result["message"]
    assert result["touched"] == [] and tab.clicks == [] and tab.closed and portal.dropped


def test_two_add_buttons_the_one_after_the_text_box_is_used():
    tab = FakeSisTab(buttons=2)
    assert drive(tab, ["IT3080"])["status"] == "finished" and tab.submissions == [["IT3080"]]


def test_a_class_registration_waiting_in_the_window_keeps_it_open():
    tab = FakeSisTab()
    portal = Portal(tab, holding=True)
    drive(tab, ["IT3080"], portal=portal)
    assert tab.closed and not portal.dropped


# --- the draft and its approval -----------------------------------------------------------------
class FakePortal:
    def __init__(self, *results):
        self.results, self.calls = list(results), []

    def run(self, *args):
        self.calls.append(args)
        return self.results.pop(0)


def confirmed(minutes_ago=0, operation=None, **extra):
    stamp = (task_registration.now_local() - timedelta(minutes=minutes_ago)).isoformat()
    task = {"id": "t", "intent": {"action": "course_register", "registration_operation": operation},
            "confirmed": True, "confirmed_at": stamp, "term": "20262", "selection": [{"course_code": "IT3080"}], **extra}
    return {"pending": task}, task


def submit(state, task, portal, monkeypatch, operation=None):
    monkeypatch.setattr(task_courses, "portal", portal)
    return task_registration.RegistrationTaskMixin().course_submission(
        SimpleNamespace(registration_operation=operation), state, task)


def test_a_new_request_is_a_preview_and_the_portal_is_not_opened(monkeypatch):
    portal = FakePortal()
    monkeypatch.setattr(task_courses, "portal", portal)
    monkeypatch.setattr(task_registration, "profile_report", lambda codes, semester: (["Theo hồ sơ học tập: IT3080 cần IT3040"], False))
    state = {"pending": {"id": "t"}}
    intent = Intent(action="course_register", semester="20262",
                                      registrations=[{"course_code": "it3080"}, {"course_code": "IT3080"}])
    answer = task_registration.RegistrationTaskMixin().registration(intent, state, "s")
    assert answer.task_status == "awaiting_confirmation" and portal.calls == []
    assert state["pending"]["selection"] == [{"course_code": "IT3080"}] and state["pending"]["term"] == "20262"
    assert "kỳ 20262" in answer.answer and "IT3080 cần IT3040" in answer.answer and "Gửi đăng ký" in answer.answer


def test_the_credit_limit_of_the_profile_stops_the_draft(monkeypatch):
    monkeypatch.setattr(task_registration, "profile_report", lambda codes, semester: (["Vượt 24 tín chỉ"], True))
    state = {"pending": {"id": "t"}}
    intent = Intent(action="course_register", registrations=[{"course_code": "IT3080"}])
    answer = task_registration.RegistrationTaskMixin().registration(intent, state, "s")
    assert answer.task_status == "needs_information" and "selection" not in state["pending"]


def test_the_table_seen_on_the_portal_is_confirmed_again_and_bound_to_the_hash(monkeypatch):
    portal = FakePortal({"status": "table_review", "term": "20262", "rows": [ROW], "codes": ["MI1114"]})
    state, task = confirmed()
    before = confirmations.draft_hash(task)
    answer = submit(state, task, portal, monkeypatch)
    assert answer.task_status == "awaiting_confirmation" and task["confirmed"] is False
    assert task["course_table"] == [{"code": "MI1114", "name": "Giải tích II", "status": "Đăng ký thành công", "credits": "3"}]
    assert "MI1114" in answer.answer and "bảng gửi đi sẽ gồm: MI1114, IT3080" in answer.answer
    assert confirmations.draft_hash(task) != before  # a confirmation of the first preview no longer fits
    task.update(confirmed=True, confirmed_at=task_registration.now_local().isoformat())
    portal.results.append({"status": "finished", "sent": True, "term": "20262", "notices": [], "rows": [ROW],
                           "results": [{"code": "IT3080", "status": "in_table", "portal_status": "Đăng ký thành công"}]})
    answer = submit(state, task, portal, monkeypatch)
    assert portal.calls[-1] == ("sis_courses", ["IT3080"], "register", "20262", ["MI1114"])
    assert answer.task_status == "done" and state["pending"] is None
    assert "IT3080: có trong bảng đăng ký" in answer.answer and "“Đăng ký thành công”" in answer.answer


def test_a_stop_after_typing_says_what_waits_unsent(monkeypatch):
    portal = FakePortal({"status": "mismatch", "message": "Không thấy đúng một nút “Gửi đăng ký”; app dừng lại.",
                         "touched": ["IT3080"]})
    state, task = confirmed()
    answer = submit(state, task, portal, monkeypatch)
    assert "CHƯA bấm “Gửi đăng ký”: IT3080" in answer.answer and state["pending"] is None


def test_a_stale_consent_is_shown_again_before_ctt_sis_is_opened(monkeypatch):
    portal = FakePortal()
    state, task = confirmed(minutes_ago=31, course_table=[ROW])
    answer = submit(state, task, portal, monkeypatch)
    assert portal.calls == [] and answer.task_status == "awaiting_confirmation" and "course_table" not in task


def test_the_closed_period_ends_the_draft_with_the_page_notice(monkeypatch):
    portal = FakePortal({"status": "closed", "term": "20262", "message": "không phải thời điểm đăng ký môn học của học kỳ 20262"})
    state, task = confirmed()
    answer = submit(state, task, portal, monkeypatch)
    assert "không phải thời điểm đăng ký" in answer.answer and state["pending"] is None


def test_dropping_a_course_is_a_dangerous_confirmation():
    pending = {"id": "t", "intent": {"action": "course_register", "registration_operation": "cancel"}}
    action = confirmations.confirm_action(pending, task_registration.now_local())
    assert action["danger"] is True and action["confirm_label"] == "Xác nhận hủy học phần"


def test_the_sign_in_is_waited_for_in_the_same_turn(monkeypatch):
    finished = {"status": "finished", "sent": True, "term": "20262", "notices": [], "rows": [],
                "results": [{"code": "IT3080", "status": "in_table", "portal_status": "Đăng ký thành công"}]}
    portal = FakePortal({"status": "authentication_required"}, finished)
    state, task = confirmed()
    answer = submit(state, task, portal, monkeypatch)
    assert portal.calls[0] == ("sis_courses", ["IT3080"], "register", "20262", [])
    assert portal.calls[1][:6] == ("sis_courses", ["IT3080"], "register", "20262", [], task_courses.SIGN_IN_WAIT)
    assert answer.task_status == "done" and task_courses.CLOSED_WINDOW in answer.answer


def test_a_sign_in_not_done_in_time_keeps_the_confirmed_draft(monkeypatch):
    portal = FakePortal({"status": "authentication_required"}, {"status": "authentication_required"})
    state, task = confirmed()
    answer = submit(state, task, portal, monkeypatch)
    assert answer.task_status == "authentication_required" and state["pending"] is task and task["confirmed"]
