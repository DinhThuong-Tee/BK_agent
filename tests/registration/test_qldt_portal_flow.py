"""The QLĐT portal flow on a pure-Python page (tests/registration/qldt_fake.py), so it runs without Chrome.

The final "Xác nhận" on the portal sends every class in "Đã chọn" and every class in "Yêu cầu hủy" (see the
HTML mock). The app must therefore never press "Xác nhận đăng ký" while classes outside the confirmed draft
are pending, must clear its own ticks whenever it stops, and must report what the portal shows.
"""
import pytest

from app.skill_runtime.academic_registration.qldt_portal import QldtPortal
from tests.registration.qldt_fake import FakeQldtPage


class FakePortal(QldtPortal):
    def __init__(self, page):
        super().__init__(timeout_ms=1000)
        self.fake = page

    def _browser_page(self):
        return self.fake

    def run(self, operation, *args):  # same thread: the fake page is not thread-bound
        return getattr(self, "_" + operation)(*args)


def sign_in(page):
    page.study_open = page.reg_open = True
    page.version += 1


@pytest.fixture
def page():
    fake = FakeQldtPage()
    sign_in(fake)
    return fake


def test_a_clean_registration_sends_only_the_draft(page):
    portal = FakePortal(page)
    assert portal.run("prepare", ["166087"], "register", "20261")["status"] == "captcha_required"
    page.tick_recaptcha()
    result = portal.run("submit", ["166087"], "register")
    assert result == {"status": "finished", "results": [{"code": "166087", "status": "registered"}]}
    assert page.submissions == [{"register": ["166087"], "cancel": []}]


def test_a_class_that_is_not_found_is_skipped_and_the_others_go_on(page):
    portal = FakePortal(page)
    # REG-08: 999999 is not on the portal; 162559 is still ticked and the confirmation opens for it alone.
    result = portal.run("prepare", ["162559", "999999"], "register", "20261")
    assert result["status"] == "captcha_required" and result["codes"] == ["162559"]
    assert result["skipped"] == [{"code": "999999", "status": "not_found"}]
    page.tick_recaptcha()
    assert portal.run("submit", ["162559"], "register")["results"] == [{"code": "162559", "status": "registered"}]
    assert page.submissions == [{"register": ["162559"], "cancel": []}]


def test_a_full_class_is_skipped_without_ticking_it(page):
    portal = FakePortal(page)
    result = portal.run("prepare", ["760814", "166087"], "register", "20261")
    assert result["status"] == "captcha_required" and result["codes"] == ["166087"]
    assert result["skipped"] == [{"code": "760814", "status": "unavailable"}]
    assert "760814" not in page.checked


def test_a_portal_notice_clears_the_ticks_and_retries_without_that_class(page):
    portal = FakePortal(page)
    page.classes.append({"code": "162560", "course": "IT3083", "kind": "LT+BT", "clash": "162559"})
    result = portal.run("prepare", ["162559", "162560"], "register", "20261")
    assert result["status"] == "captcha_required" and result["codes"] == ["162559"]
    assert [entry["code"] for entry in result["skipped"]] == ["162560"]
    assert "Trùng thời khoá biểu" in result["skipped"][0]["messages"][0]
    assert page.checked == {"162559"}, "the refused class must not stay ticked"


def test_when_no_class_can_be_ticked_the_run_stops_and_sends_nothing(page):
    portal = FakePortal(page)
    result = portal.run("prepare", ["999999", "760814"], "register", "20261")
    assert result["status"] == "not_found" and len(result["skipped"]) == 2
    assert page.checked == set() and not page.review and page.submissions == []


def test_a_class_left_ticked_on_the_portal_is_cleared_and_never_sent(page):
    portal = FakePortal(page)
    page.checked.add("162559")  # left ticked by an earlier run that was abandoned
    page.version += 1
    assert portal.run("prepare", ["166087"], "register", "20261")["status"] == "captcha_required"
    page.tick_recaptcha()
    portal.run("submit", ["166087"], "register")
    assert page.submissions == [{"register": ["166087"], "cancel": []}]
    assert "162559" not in page.result


def test_a_stray_class_that_cannot_be_cleared_stops_before_the_confirmation(page, monkeypatch):
    portal = FakePortal(page)
    monkeypatch.setattr(portal, "_undo", lambda page: False)  # the portal offers no “Hủy thay đổi”
    page.checked.add("162559")
    page.version += 1
    result = portal.run("prepare", ["166087"], "register", "20261")
    assert result["status"] == "stray_pending" and result["codes"] == ["162559"]
    assert not page.review and not page.final and page.submissions == []


def test_a_cancellation_never_registers_another_class(page):
    portal = FakePortal(page)
    page.checked.add("162559")
    page.version += 1
    assert portal.run("prepare", ["100001"], "cancel", "20261")["status"] == "captcha_required"
    page.tick_recaptcha()
    result = portal.run("submit", ["100001"], "cancel")
    assert result["results"] == [{"code": "100001", "status": "cancelled"}]
    assert page.submissions == [{"register": [], "cancel": ["100001"]}]


def test_a_cancellation_waits_for_the_step_2_rows_before_saying_not_registered():
    page = FakeQldtPage(step2_delay_ms=300)
    sign_in(page)
    result = FakePortal(page).run("prepare", ["100001"], "cancel", "20261")
    assert result["status"] == "captcha_required", result
    assert page.cancel == {"100001"}


def test_a_class_that_is_not_registered_is_reported_as_such(page):
    result = FakePortal(page).run("prepare", ["123456"], "cancel", "20261")
    assert result == {"status": "finished", "results": [{"code": "123456", "status": "not_registered"}]}


def test_the_student_pressing_xac_nhan_themselves_is_read_back_from_the_portal(page):
    portal = FakePortal(page)
    portal.run("prepare", ["166087"], "register", "20261")
    page.tick_recaptcha()
    page.student_presses_final()
    result = portal.run("submit", ["166087"], "register")
    assert result == {"status": "finished", "results": [{"code": "166087", "status": "registered"}]}


def test_a_closed_dialog_with_nothing_sent_is_still_reported_as_closed(page):
    portal = FakePortal(page)
    portal.run("prepare", ["166087"], "register", "20261")
    page.final = False  # the student pressed “Đóng”
    page.version += 1
    assert portal.run("submit", ["166087"], "register")["status"] == "confirmation_closed"


def test_the_wrong_term_ticks_nothing(page):
    result = FakePortal(page).run("prepare", ["166087"], "register", "20252")
    assert result == {"status": "wrong_term", "term": "20261"}
    assert page.checked == set()


def test_the_send_buttons_are_never_pressed_off_the_portal(page):
    # Framework review §2.4: the host is checked right before each button that sends, not only on load.
    from app.skill_runtime.academic_registration.qldt_portal import PortalMismatch
    portal = FakePortal(page)
    page.url = "https://qldt.example.net/students"
    with pytest.raises(PortalMismatch, match="không còn là QLĐT"):
        portal.run("prepare", ["166087"], "register", "20261")
    assert not page.review and page.submissions == [] and page.checked == set()


def test_the_final_button_is_not_pressed_from_the_sign_in_page(page):
    from app.skill_runtime.academic_registration.qldt_portal import PortalMismatch
    portal = FakePortal(page)
    assert portal.run("prepare", ["166087"], "register", "20261")["status"] == "captcha_required"
    page.tick_recaptcha()
    page.url = "https://login.microsoftonline.com/common/oauth2"  # counts as "on the portal" for loading, not for sending
    with pytest.raises(PortalMismatch):
        portal.run("submit", ["166087"], "register")
    assert page.submissions == []
