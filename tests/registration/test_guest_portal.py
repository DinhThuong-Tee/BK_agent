"""Cổng trường đọc cho người dùng của agent ngoài app (chủ dự án, 2026-12-25; mcp_servers/DECISIONS.md D33): cửa sổ và hồ sơ
Chrome mới cho mỗi lời gọi, hỏi «Đồng ý» trước, không đụng phiên đăng nhập, điểm đã lưu hay lần đọc gần nhất của sinh viên.

Không mở Chrome thật: ``Window`` thay trang Playwright; bản đọc của từng trang lấy từ test của chính trang đó."""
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


class Window:
    """The page of the guest's window: ``answer`` is the button pressed on the asking page ("yes", "no"), or an error."""

    def __init__(self, answer="yes"):
        self.answer, self.shown = answer, ""

    def set_content(self, html):
        self.shown = html

    def bring_to_front(self):
        pass

    def wait_for_function(self, script, **options):
        if isinstance(self.answer, Exception):
            raise self.answer

    def evaluate(self, script):
        return self.answer


@pytest.fixture
def guest(tmp_path, monkeypatch):
    """Guest windows in a temporary folder; returns set_up(answer, result) -> {"windows", "profiles", "waits"} so far."""
    monkeypatch.setattr(guest_portal, "GUEST_DIR", tmp_path / "guest-browser")
    seen = {"windows": [], "profiles": [], "waits": []}

    def set_up(answer="yes", result=None, operation="aggregate_result"):
        def window(self):
            assert self.profile.is_dir() and self.profile.parent == tmp_path / "guest-browser"
            (self.profile / "Cookies").write_text("phiên của khách", encoding="utf-8")
            seen["profiles"].append(self.profile)
            seen["windows"].append(Window(answer))
            return seen["windows"][-1]

        def operate(self, wait, should_stop):
            seen["waits"].append(wait)
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(guest_portal.GuestPortal, "_window", window)
        monkeypatch.setattr(guest_portal.GuestPortal, "_" + operation, operate)
        return seen
    return set_up


def test_the_window_asks_first_then_reads_and_leaves_nothing(guest) -> None:
    seen = guest(result={"status": "finished", "body": "[]"})
    assert guest_portal.read("aggregate_result") == {"status": "finished", "body": "[]"}
    page = seen["windows"][0].shown
    assert "không phải BK-Agent" in page and "bảng điểm tổng hợp" in page and "Từ chối" in page and "%s" not in page
    assert 0 < seen["waits"][0] <= guest_portal.WAIT < qldt_portal.RUN_TIMEOUT
    assert not seen["profiles"][0].exists()


def test_each_read_has_a_new_empty_profile_never_the_students(guest) -> None:
    seen = guest(result={"status": "finished", "body": "[]"})
    guest_portal.read("aggregate_result")
    guest_portal.read("aggregate_result")
    first, second = seen["profiles"]
    assert first != second and qldt_portal.PROFILE not in (first, second)
    assert qldt_portal.PROFILE not in first.parents and qldt_portal.portal.profile == qldt_portal.PROFILE


@pytest.mark.parametrize("answer, status", [
    ("no", "declined"), (RuntimeError("Target page, context or browser has been closed"), "declined"),
    (TimeoutError("Timeout 130000ms exceeded."), "unanswered")])
def test_without_a_yes_no_portal_is_opened(guest, answer, status) -> None:
    seen = guest(answer=answer, result={"status": "finished", "body": "[]"})
    assert guest_portal.read("aggregate_result") == {"status": status}
    assert seen["waits"] == [] and not seen["profiles"][0].exists()


@pytest.mark.parametrize("result, status", [
    (qldt_portal.PortalMismatch("trang lạ"), "mismatch"), (RuntimeError("net::ERR"), "unavailable"),
    ({"status": "authentication_required"}, "authentication_required"), ({"status": "stopped"}, "declined")])
def test_a_read_that_fails_says_why_and_leaves_nothing(guest, result, status) -> None:
    seen = guest(result=result)
    answer = guest_portal.answer("aggregate_result", lambda result: "bảng")
    assert answer == {"found": False, "status": status, "text": guest_portal.NOTES.get(status, guest_portal.UNREADABLE)}
    assert not seen["profiles"][0].exists()


def test_the_profile_of_a_run_the_app_did_not_finish_is_removed(guest, tmp_path) -> None:
    guest(result={"status": "finished", "body": "[]"})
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
