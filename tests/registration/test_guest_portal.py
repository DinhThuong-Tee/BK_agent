"""Cổng trường đọc cho người dùng của agent ngoài app (chủ dự án, 2026-12-25; mcp_servers/DECISIONS.md D33): cửa sổ và hồ sơ
Chrome mới cho mỗi lời gọi, mở thẳng trang đăng nhập của Trường, không đụng phiên đăng nhập, điểm đã lưu hay lần đọc gần
nhất của sinh viên.

Không mở Chrome thật: ``operate`` thay việc đọc trang; bản đọc của từng trang lấy từ test của chính trang đó."""
from __future__ import annotations

import threading
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.skill_runtime.academic_progress import portal_marks
from app.skill_runtime.academic_registration import guest_portal, qldt_portal
from app.skill_runtime.timetable_lookup import portal_timetable
from tests.personal_calendar.test_portal_timetable import READ as TIMETABLE
from tests.registration.test_portal_marks import READ as MARKS


@pytest.fixture
def guest(tmp_path, monkeypatch):
    """Guest windows in a temporary folder; returns set_up(result, closed) -> {"profiles", "waits"} so far."""
    monkeypatch.setattr(guest_portal, "GUEST_DIR", tmp_path / "guest-browser")
    seen = {"profiles": [], "waits": []}

    def set_up(result=None, closed=False, operation="aggregate_result"):
        def operate(self, wait, should_stop):
            assert self.profile.is_dir() and self.profile.parent == tmp_path / "guest-browser"
            (self.profile / "Cookies").write_text("phiên của khách", encoding="utf-8")
            seen["profiles"].append(self.profile)
            seen["waits"].append(wait)
            self.context_closed = closed
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(guest_portal.GuestPortal, "_" + operation, operate)
        return seen
    return set_up


def test_a_read_waits_for_the_sign_in_and_leaves_nothing(guest) -> None:
    seen = guest({"status": "finished", "body": "[]"})
    assert guest_portal.read("aggregate_result") == {"status": "finished", "body": "[]"}
    assert seen["waits"] == [guest_portal.WAIT] and guest_portal.WAIT < qldt_portal.RUN_TIMEOUT
    assert not seen["profiles"][0].exists()


def test_the_window_opens_on_the_portal_itself(monkeypatch, tmp_path) -> None:
    """No page of BK-Agent's before the sign-in (owner, 2026-12-25: the portal is a public site)."""
    class Page:
        url, went = "about:blank", []

        def goto(self, address, **options):
            self.went.append(address)

    page = Page()
    monkeypatch.setattr(guest_portal.GuestPortal, "_window", lambda self: page)
    assert guest_portal.GuestPortal(profile=tmp_path)._browser_page() is page
    assert page.went == [qldt_portal.START_URL]


@pytest.mark.parametrize("operation", ["register", "cancel", "sis_courses", "drop_browser", ""])
def test_a_guest_can_only_read(guest, tmp_path, operation) -> None:
    guest()
    with pytest.raises(ValueError):
        guest_portal.read(operation)
    assert not (tmp_path / "guest-browser").exists()
    assert guest_portal.READS <= qldt_portal.READ_ONLY


def test_each_read_has_a_new_empty_profile_never_the_students(guest) -> None:
    seen = guest({"status": "finished", "body": "[]"})
    guest_portal.read("aggregate_result")
    guest_portal.read("aggregate_result")
    first, second = seen["profiles"]
    assert first != second and qldt_portal.PROFILE not in (first, second)
    assert qldt_portal.PROFILE not in first.parents and qldt_portal.portal.profile == qldt_portal.PROFILE


@pytest.mark.parametrize("failure, closed", [
    (RuntimeError("Page.wait_for_timeout: Target page, context or browser has been closed"), False),
    (RuntimeError("net::ERR_ABORTED"), True)])
def test_closing_the_window_is_a_refusal(guest, failure, closed) -> None:
    seen = guest(failure, closed)
    assert guest_portal.read("aggregate_result") == {"status": "declined"}
    assert not seen["profiles"][0].exists()


@pytest.mark.parametrize("result, status", [
    (qldt_portal.PortalMismatch("trang lạ"), "mismatch"), (RuntimeError("net::ERR"), "unavailable"),
    ({"status": "authentication_required"}, "authentication_required"), ({"status": "stopped"}, "declined")])
def test_a_read_that_fails_says_why_and_leaves_nothing(guest, result, status) -> None:
    seen = guest(result)
    answer = guest_portal.answer("aggregate_result", lambda result: "bảng")
    assert answer == {"found": False, "status": status, "text": guest_portal.NOTES.get(status, guest_portal.UNREADABLE)}
    assert not seen["profiles"][0].exists()


def test_the_profile_of_a_run_the_app_did_not_finish_is_removed(guest, tmp_path) -> None:
    guest({"status": "finished", "body": "[]"})
    left = tmp_path / "guest-browser" / "guest-cu"
    left.mkdir(parents=True)
    (left / "Cookies").write_text("x", encoding="utf-8")
    guest_portal.read("aggregate_result")
    assert list((tmp_path / "guest-browser").iterdir()) == []


def test_one_guest_at_a_time_and_the_students_window_is_not_held_up(guest, monkeypatch) -> None:
    guest()
    inside, leave = threading.Event(), threading.Event()

    def slow(self, wait, should_stop):
        inside.set()
        leave.wait(10)
        return {"status": "finished", "body": "[]"}

    monkeypatch.setattr(guest_portal.GuestPortal, "_aggregate_result", slow)
    thread = threading.Thread(target=guest_portal.read, args=("aggregate_result",))
    thread.start()
    assert inside.wait(5)
    try:
        assert guest_portal.answer("my_timetable", str)["status"] == "busy"
        assert qldt_portal.portal.busy.locked() is False
    finally:
        leave.set()
        thread.join()


def test_the_guests_window_is_never_opened_twice(monkeypatch) -> None:
    """A window the user closed during the read is a refusal, not a crash to recover from."""
    opened = []
    portal_of_guest = guest_portal.GuestPortal(profile=guest_portal.GUEST_DIR / "guest-test")

    def closed(self):
        opened.append(1)
        raise RuntimeError("Target page, context or browser has been closed")

    monkeypatch.setattr(guest_portal.GuestPortal, "_open_page", closed)
    with pytest.raises(RuntimeError):
        portal_of_guest._browser_page()
    assert opened == [1]


# --- the routes the MCP tools call --------------------------------------------------------------------------------------

@pytest.fixture
def http():
    with patch.object(portal_marks, "_last", {}), patch.object(portal_timetable, "_last", {}):
        yield TestClient(app)


def post(http, page, result):
    with patch.object(guest_portal, "read", return_value=result) as read, \
            patch.object(qldt_portal.portal, "run", side_effect=AssertionError("the student's window")):
        answer = http.post(f"/v1/guest-portal/{page}", json={})
    assert answer.status_code == 200, answer.text
    return answer.json(), read.call_args.args[0]


def test_marks_and_timetable_come_back_as_tables_and_are_not_kept(http) -> None:
    marks, operation = post(http, "marks", MARKS)
    assert operation == "course_marks" and marks["found"] is True and "| 20221 |" in marks["text"]
    assert portal_marks.SAVE_HINT not in marks["text"] and portal_marks._last == {}
    timetable, operation = post(http, "timetable", TIMETABLE)
    assert operation == "my_timetable" and timetable["found"] is True and "172188" in timetable["text"]
    assert portal_timetable.OFFER not in timetable["text"] and portal_timetable._last == {}


@pytest.mark.parametrize("page", ["gpa", "marks", "program", "timetable"])
def test_a_read_that_did_not_happen_never_falls_back_to_the_students_data(http, page, monkeypatch) -> None:
    from mcp_servers.services.academic_progress import progress

    monkeypatch.setattr(progress, "answer", lambda *args: ("ĐIỂM CỦA CHỦ", "done"))
    monkeypatch.setattr(progress, "saved_courses", lambda: pytest.fail("the student's saved grades were read"))
    for status in ("declined", "authentication_required", "timeout", "busy", "unavailable"):
        answer, _ = post(http, page, {"status": status})
        assert answer == {"found": False, "status": status, "text": guest_portal.NOTES.get(status, guest_portal.UNREADABLE)}


@pytest.mark.parametrize("page, result", [
    ("gpa", {"status": "finished", "body": "<html>"}), ("marks", {"status": "finished", "records": "x"}),
    ("program", {"status": "finished", "records": "x"}), ("timetable", {"status": "finished", "headers": ["lạ"], "rows": [[["a"]]]})])
def test_a_page_it_does_not_know_is_not_shown(http, page, result) -> None:
    answer, _ = post(http, page, result)
    assert answer["found"] is False and answer["status"] == "data"


def test_the_routes_are_for_this_machine_and_not_in_the_api_docs(http) -> None:
    assert http.post("/v1/guest-portal/gpa", json={}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert http.get("/v1/guest-portal/gpa").status_code in (404, 405)
    assert not [path for path in app.openapi()["paths"] if "guest-portal" in path]


def test_the_students_own_answers_keep_their_words() -> None:
    attempts, skipped = portal_marks.parse(MARKS["records"])
    assert portal_marks.render(attempts, skipped).endswith(portal_marks.SAVE_HINT)
    classes = portal_timetable.parse(TIMETABLE["headers"], TIMETABLE["rows"])
    assert portal_timetable.render(classes).endswith(portal_timetable.OFFER)
