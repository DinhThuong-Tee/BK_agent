"""Thời khóa biểu của chính sinh viên đọc từ QLĐT (chỉ đọc), bản nháp đưa các lớp vào lịch và bản nháp sửa lớp đã có
trong lịch theo QLĐT, chỉ lưu sau «Cho phép một lần». Các ô theo mẫu trang thật chủ dự án gửi ngày 2026-12-09.

Lệnh «/tkb qldt [vào lịch | cập nhật]» đã bỏ (chủ dự án, 2026-12-11): test gọi thẳng code skill mà lệnh từng chạy và dựng
TaskAgent bằng ý định ép sẵn như lệnh cũ (``into_calendar``, ``refresh``); bước xác nhận vẫn qua POST /v1/chat."""
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.core.chat import api as chat_api
from app.core.chat import commands
from app.core.skills.api import Draft, ToolRetry
from app.core.tasks import task_agent
from app.core.tasks.helpers import reply
from app.core.tasks.intent_schema import Intent
from app.main import app
from app.schemas import ChatRequest
from app.skill_runtime.academic_registration import qldt_portal
from app.skill_runtime.personal_calendar import calendar_store
from app.skill_runtime.personal_calendar.task_calendar import CLASS_REFRESH_QLDT
from app.skill_runtime.timetable_lookup import agent_tools, portal_timetable
from mcp_servers.services.timetable_lookup import compare

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
NOW = datetime(2026, 12, 9, 8, 0, tzinfo=TZ)
HEADERS = ["STT", "Học phần", "Hình thức giảng dạy", "Điểm", "Lịch học", "Vắng", "Giảng viên", "Trạng thái thi",
           "Phản hồi của SV"]
ROWS = [
    [["1"], ["Đồ án nghiên cứu Cử nhân (Khoa học máy tính)", "767793 - IT4998 (DATN)"], ["Offline"], [], [], ["0"],
     ["HD 1: Trần Văn Hướng"], [], ["-"]],
    [["2"], ["Triết học Mác - Lênin", "172188 - SSH1111 (LT)"], ["Offline", "Code: 1a27bqv"], [],
     ["Sáng T3, Tuần: 3-19", "Tiết 5 - 6 [10:15 - 11:45]", "D3-101", "Kỳ AB"], ["1"], [], [], ["-"]],
    [["3"], ["Tư tưởng Hồ Chí Minh", "175613 - SSH1151 (BT)"], ["Offline", "Code: wdd1iyf"], [],
     ["Sáng T5, Tuần: 3,5,7,9,12,14,16,18", "Tiết 1 - 3 [06:45 - 09:10]", "D3-501", "Kỳ AB"], ["0"], [], [], ["-"]],
    [["4"], ["Triết học Mác - Lênin", "172190 - SSH1111 (BT)"], ["Offline", "Code: nrpcf3z"], [],
     ["Sáng T5, Tuần: 3,5,7,9,11,13,15,17", "Tiết 5 - 6 [10:15 - 11:45]", "D5-202", "Kỳ AB", "Thay đổi:",
      "1. Buổi học ngày 15-10-2026, từ 10:15 đến 11:45 tại D5-202 nghỉ D5-202(Lí do: Đại lễ đại học)",
      "2. Buổi học ngày 24-12-2026, từ 10:15 đến 11:45 tại D5-202 nghỉ D5-202(Lí do: Giảng viên đi công tác)"],
     ["1"], [], [], ["-"]],
]
READ = {"status": "finished", "headers": HEADERS, "rows": ROWS, "paged": False}


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    portal_timetable._last.clear()
    monkeypatch.setattr(portal_timetable, "now_local", lambda: NOW)
    monkeypatch.setattr(compare, "now_local", lambda: NOW)   # the refresh of saved classes reads it (task_refresh)
    monkeypatch.setattr("app.core.tasks.task_agent.now_local", lambda: NOW)
    yield
    portal_timetable._last.clear()


@pytest.fixture
def http():
    with TestClient(app) as client:
        yield client


def say(http, session, text, **extra):
    response = http.post("/v1/chat", json={"question": text, "session_id": session, "request_id": str(uuid4()), **extra})
    assert response.status_code == 200, response.text
    return response.json()


def run_task(session, intent):
    """The TaskAgent with the intent built in code (as the old command did): it keeps the draft in the session."""
    request = ChatRequest(question="thời khóa biểu QLĐT", session_id=session, request_id=str(uuid4()))
    token = task_agent.FORCED_INTENT.set(intent)
    try:
        result = task_agent.agent.handle(request)
    finally:
        task_agent.FORCED_INTENT.reset(token)
    return result.model_dump(mode="json")


def show():
    """What the old «/tkb qldt» ran: the timetable read from QLĐT, read only."""
    return reply(*portal_timetable.command_answer()).model_dump(mode="json")


def into_calendar(session):
    """What the old «/tkb qldt vào lịch» ran: the read of a moment ago (or a fresh one), then a calendar draft."""
    classes, status = (portal_timetable.last(), "finished")
    if classes is None:
        classes, status = portal_timetable.read()
    if classes is None:
        return run_task(session, Intent(action="clarify", clarification=portal_timetable.note(status)))
    intent, note = portal_timetable.calendar_intent(classes)
    return run_task(session, intent or Intent(action="clarify", clarification=note))


def refresh(session):
    """What the old «/tkb qldt cập nhật» ran: always a fresh read, then the draft fixing the saved classes."""
    classes, status = portal_timetable.read()
    if classes is None:
        return run_task(session, Intent(action="clarify", clarification=portal_timetable.note(status)))
    return run_task(session, Intent(action="calendar_update", continuation=False, query=CLASS_REFRESH_QLDT))


def test_tkb_qldt_is_no_longer_a_command():
    for text in ("/tkb qldt", "/tkb qldt vào lịch", "/tkb qldt cập nhật"):
        assert commands.parse(text) is None


def test_the_cells_become_classes_with_their_meetings():
    classes = portal_timetable.parse(HEADERS, ROWS)
    assert [row["class_code"] for row in classes] == ["767793", "172188", "175613", "172190"]
    thesis, philosophy, _, exercise = classes
    assert thesis["meetings"] == [] and thesis["kind"] == "DATN" and thesis["course_code"] == "IT4998"
    assert philosophy["title"] == "Triết học Mác - Lênin" and philosophy["kind"] == "LT"
    assert philosophy["meetings"] == [{"weekday": "T3", "session": "S", "weeks": list(range(3, 20)), "periods": [5, 6],
                                       "clock": ["10:15", "11:45"], "room": "D3-101"}]
    assert exercise["meetings"][0]["weeks"] == [3, 5, 7, 9, 11, 13, 15, 17] and len(exercise["changes"]) == 2
    assert not any(row["issues"] for row in classes)
    assert "Trần Văn Hướng" not in str(classes) and "1a27bqv" not in str(classes)  # lecturer and online code dropped


def test_two_meetings_in_one_cell_stay_apart_and_an_unknown_line_is_reported():
    cell = ["Sáng T2, Tuần: 2-9", "Tiết 1 - 3 [06:45 - 09:10]", "D9-101", "Kỳ AB",
            "Chiều T4, Tuần: 2-9", "Tiết 4 - 6", "TC-208", "Kỳ AB", "một dòng lạ thêm vào"]
    (row,) = portal_timetable.parse(HEADERS, [[["1"], ["Giải tích", "700001 - MI1111 (LT+BT)"], [], [], cell]])
    first, second = row["meetings"]
    assert (first["weekday"], first["room"], first["clock"]) == ("T2", "D9-101", ["06:45", "09:10"])
    assert (second["weekday"], second["session"], second["periods"], second["room"]) == ("T4", "C", [4, 6], "TC-208")
    assert "clock" not in second and row["kind"] == "LT+BT"
    assert row["issues"] == ["dòng “một dòng lạ thêm vào” không đọc được"]


def test_a_page_without_the_known_columns_is_not_used():
    with pytest.raises(portal_timetable.PortalData):
        portal_timetable.parse(["STT", "Tên"], ROWS)
    with patch.object(qldt_portal.portal, "run", return_value={"status": "finished", "headers": ["STT"], "rows": []}):
        assert portal_timetable.read() == (None, "data")


def test_tkb_qldt_shows_the_timetable_and_writes_nothing():
    with patch.object(qldt_portal.portal, "run", return_value=READ) as run:
        answer = show()
    run.assert_called_once_with("my_timetable")
    text = answer["answer"]
    assert "| 172188 | SSH1111 | Triết học Mác - Lênin | LT | T3 | 10:15–11:45 | 3-19 (15/09–05/01) | D3-101 |" in text
    assert "| 767793 | IT4998 |" in text and "không có lịch cố định" in text
    assert "24-12-2026" in text and "15-10-2026" not in text and "1 thay đổi của các buổi đã qua" in text
    assert "Mình chưa đưa lớp nào vào lịch" in text and "đưa thời khóa biểu vào lịch" in text
    assert "/tkb" not in text, "no removed command in the hint"
    assert "Trần Văn Hướng" not in text
    assert calendar_store.all_events() == [] and not any(a["type"] == "confirm_draft" for a in answer["actions"])


def test_tkb_qldt_waits_for_the_sign_in_then_reads():
    answers = iter([{"status": "authentication_required"}, READ])
    with patch.object(qldt_portal.portal, "run", side_effect=lambda *args: next(answers)) as run:
        text = show()["answer"]
    assert run.call_count == 2 and run.call_args.args[:2] == ("my_timetable", qldt_portal.SIGN_IN_WAIT)
    assert "| 172190 |" in text


def test_tkb_qldt_says_why_when_the_student_never_signs_in():
    with patch.object(qldt_portal.portal, "run", return_value={"status": "authentication_required"}):
        text = show()["answer"]
    assert "chưa thấy bạn đăng nhập" in text and "|" not in text


def test_into_the_calendar_only_after_the_button(http):
    session = str(uuid4())
    with patch.object(qldt_portal.portal, "run", return_value=READ) as run:
        show()
        draft = into_calendar(session)
    assert run.call_count == 1, "the read of a moment ago is used, the portal is not opened again"
    assert draft["task_status"] == "awaiting_confirmation", draft["answer"]
    assert calendar_store.all_events() == []                        # nothing written before the button
    card = next(action for action in draft["actions"] if action["type"] == "confirm_draft")
    done = say(http, session, "Xác nhận", control="confirm", draft_id=card["draft_id"], draft_hash=card["draft_hash"])
    # saved on this computer; the test has no Telegram account, so the reminders wait for it ("setup_required")
    assert done["task_status"] in {"done", "setup_required"} and "Đã lưu" in done["answer"], done["answer"]
    saved = calendar_store.all_events()
    assert sorted({event["class_code"] for event in saved}) == ["172188", "172190", "175613"]  # no thesis meetings
    rooms = {event["class_code"]: event.get("room") for event in saved}
    assert rooms["172188"] == "D3-101" and rooms["172190"] == "D5-202"

    with patch.object(qldt_portal.portal, "run", return_value=READ):
        again = into_calendar(session)
    assert "đã có trong lịch" in again["answer"] and not any(a["type"] == "confirm_draft" for a in again["actions"])
    assert len(calendar_store.all_events()) == len(saved)


def test_a_meeting_qldt_cancels_gets_no_reminder(http):
    session = str(uuid4())
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        draft = into_calendar(session)
    assert "24/12 (nghỉ theo QLĐT)" in draft["answer"], draft["answer"]      # shown before the button
    card = next(action for action in draft["actions"] if action["type"] == "confirm_draft")
    say(http, session, "Xác nhận", control="confirm", draft_id=card["draft_id"], draft_hash=card["draft_hash"])
    saved = {event["class_code"]: event for event in calendar_store.all_events()}
    assert "2026-12-24T10:15:00+07:00" in saved["172190"]["excluded_starts"]
    assert "Nghỉ theo QLĐT: 15/10/2026, 24/12/2026" in saved["172190"]["notes"]
    # the cancellation belongs to that class only: not to the other Thursday class (06:45), nor the Tuesday one
    assert "Nghỉ theo QLĐT" not in saved["175613"]["notes"] and "Nghỉ theo QLĐT" not in saved["172188"]["notes"]
    assert "24/12 (tuần 17 không học)" in draft["answer"]  # 175613 has no week 17 anyway: its own reason is kept


def test_only_a_plain_cancellation_is_read():
    row = {"changes": [
        "1. Buổi học ngày 15-10-2026, từ 10:15 đến 11:45 tại D5-202 nghỉ D5-202(Lí do: Đại lễ đại học)",
        "2. Buổi học ngày 15-10-2026, từ 10:15 đến 11:45 tại D5-202 nghỉ D5-202(Lí do: Đại học tổ chức Đại lễ)",
        "3. Buổi học ngày 22-10-2026, từ 10:15 đến 11:45 tại D5-202 nghỉ, học bù ngày 30-10-2026 (Lí do: x)",
        "4. Buổi học ngày 29-10-2026, từ 10:15 đến 11:45 tại D5-202 nghỉ (Lí do: đổi lịch thi)",
        "5. Buổi học ngày 05-11-2026, từ 10:15 đến 11:45 tại D5-202 chuyển sang D9-101",
        "6. Buổi học ngày 31-02-2026, từ 10:15 đến 11:45 tại D5-202 nghỉ"]}
    assert [(day.isoformat(), at) for day, at in portal_timetable.cancelled(row)] == [
        ("2026-10-15", "10:15"), ("2026-10-29", "10:15")]   # once each; make-up, move and a non-date are left out


def test_into_the_calendar_reads_the_portal_when_there_is_no_recent_read():
    with patch.object(qldt_portal.portal, "run", return_value=READ) as run:
        draft = into_calendar(str(uuid4()))
    run.assert_called_once_with("my_timetable")
    assert draft["task_status"] == "awaiting_confirmation" and calendar_store.all_events() == []


def test_the_agent_drafts_only_from_a_read_and_never_saves():
    with pytest.raises(ToolRetry):
        agent_tools.draft_portal_calendar(agent_tools.PortalClasses())
    with patch.object(qldt_portal.portal, "run", return_value=READ) as run:
        result = agent_tools.read_portal(agent_tools.NoArguments())
    run.assert_called_once_with("my_timetable")
    assert result["found"] and result["classes"] == 4 and "| 175613 |" in result["text"]
    made = agent_tools.draft_portal_calendar(agent_tools.PortalClasses(codes=["172188"]))
    assert isinstance(made, Draft) and made.intent.action == "calendar_add"
    assert {event.class_code for event in made.intent.events} == {"172188"}
    assert calendar_store.all_events() == []


def test_the_agent_read_waits_less_than_the_turn():
    with patch.object(qldt_portal.portal, "run", return_value={"status": "authentication_required"}) as run:
        result = agent_tools.read_portal(agent_tools.NoArguments())
    assert run.call_args.args[:2] == ("my_timetable", portal_timetable.AGENT_SIGN_IN_WAIT)
    assert not result["found"] and "đăng nhập" in result["text"]


class Tab:
    """The timetable page on a clock of its own: the "empty" box from the start, the API's answer ``(seconds, status)``
    and the rows after ``rows_at`` seconds (None: never)."""

    def __init__(self, url=qldt_portal.TIMETABLE_URL, api=(0, 200), rows_at=0):
        self.url, self.closed, self.visited, self.api, self.rows_at, self.now = url, False, [], api, rows_at, 0.0
        self.listen = None

    def on(self, event, listener):
        assert event == "response"
        self.listen = listener

    def set_default_timeout(self, ms):
        pass

    def goto(self, url, **kwargs):
        self.visited.append(url)
        self.answer("https://e.hust.edu.vn/student-services/api/v1/semesters", 200)
        self.answer("https://e.hust.edu.vn/api/v2" + qldt_portal.TIMETABLE_API, 204, "OPTIONS")
        self.wait_for_timeout(0)

    def answer(self, url, status, method="GET"):
        self.listen(SimpleNamespace(url=url, status=status, request=SimpleNamespace(method=method)))

    def wait_for_selector(self, selector, **kwargs):
        assert selector == qldt_portal.TIMETABLE_READY  # the "empty" box is enough for it

    def wait_for_timeout(self, ms):
        self.now += ms / 1000
        if self.api and self.now >= self.api[0]:
            api, self.api = self.api, None
            self.answer("https://e.hust.edu.vn/api/v2" + qldt_portal.TIMETABLE_API + "?payload=x", api[1])

    def shown(self):
        return ROWS if self.rows_at is not None and self.now >= self.rows_at else []

    def locator(self, selector):
        assert selector == qldt_portal.TIMETABLE_ROW
        return SimpleNamespace(count=lambda: len(self.shown()))

    def evaluate(self, script):
        return {"headers": HEADERS, "rows": self.shown(), "paged": False}

    def close(self):
        self.closed = True


def read_tab(tab, signed_in=True):
    browser = qldt_portal.QldtPortal()
    with patch.object(browser, "_browser_page", return_value=MainPage(tab)), \
            patch.object(browser, "_signed_in", return_value=signed_in), \
            patch.object(qldt_portal, "time", SimpleNamespace(monotonic=lambda: tab.now)):
        return browser._my_timetable()


class MainPage:
    def __init__(self, tab):
        self.context = type("Context", (), {"new_page": lambda _: tab})()

    def goto(self, *args, **kwargs):
        raise AssertionError("the main tab (maybe a registration dialog) is never moved")


def test_the_portal_reads_the_timetable_in_a_tab_of_its_own():
    tab = Tab()
    assert read_tab(tab) == {"status": "finished", "headers": HEADERS, "rows": ROWS, "paged": False}
    assert tab.visited == [qldt_portal.TIMETABLE_URL] and tab.closed


@pytest.mark.parametrize("answered, rows_at", [(6.3, 7.2), (14, 15), (35, 37), (None, 5)])
def test_a_slow_timetable_is_never_read_as_empty(answered, rows_at):
    """2026-12-25: the page shows its "empty" box until its API answers, 7 s after opening and at times later than 10 s;
    8 classes were read as none."""
    got = read_tab(Tab(api=answered and (answered, 200), rows_at=rows_at))
    assert got["status"] == "finished" and got["rows"] == ROWS


@pytest.mark.parametrize("api, status", [
    ((9, 200), "finished"), ((9, 500), "unavailable"), ((9, 401), "authentication_required"), (None, "timeout")])
def test_no_class_only_when_the_portal_says_so(api, status):
    tab = Tab(api=api, rows_at=None)
    got = read_tab(tab)
    assert got["status"] == status and not got.get("rows") and tab.closed
    assert tab.now < qldt_portal.TIMETABLE_WAIT + 2
    if status != "finished":
        assert "chưa có lớp" not in portal_timetable.note(status)


def test_the_portal_timetable_needs_a_sign_in():
    tab = Tab(url="https://login.microsoftonline.com/x")
    assert read_tab(tab, signed_in=False) == {"status": "authentication_required"}
    assert tab.visited == []
    assert read_tab(tab) == {"status": "authentication_required"}   # the session ended in between
    assert tab.closed


# --- «Lịch thi:» in the «Lịch học» cell (owner, 2026-12-25: a table of its own) ------------------------------------------

EXAM_ROWS = [
    # after the changes, without a number; only a past change
    [["1"], ["Tư tưởng Hồ Chí Minh", "175613 - SSH1151 (BT)"], ["Offline"], [],
     ["Sáng T5, Tuần: 3,5,7", "Tiết 1 - 3 [06:45 - 09:10]", "D3-501", "Kỳ AB", "Thay đổi:",
      "1. Buổi học ngày 15-10-2026, từ tiết 1 đến 3 tại D3-501 chuyển sang ngày 19-12-2026 tại D3,5-301 từ tiết 1 đến 3 (Lí do: x)",
      "Lịch thi:", "Mã 205955: Kíp 1 ngày 10-01-2027 tại D5-504"], ["0"], [], [], ["-"]],
    # right after the meetings: there is no change
    [["2"], ["Technical Writing and Presentation", "172899 - IT2030 (LT+BT)"], ["Offline"], [],
     ["Sáng T6, Tuần: 2-9,11-18", "Tiết 1 - 4 [06:45 - 10:05]", "D4-205", "Kỳ AB", "Lịch thi:",
      "Mã 207962: Kíp 3 ngày 18-01-2027 tại D5-302"], ["0"], [], [], ["-"]],
    # numbered, two of them, one before today
    [["3"], ["Giải tích III", "176385 - MI1131 (BT)"], ["Offline"], [],
     ["Sáng T7, Tuần: 2-9", "Tiết 5 - 6 [10:15 - 11:45]", "D9-201", "Kỳ AB", "Lịch thi:",
      "1. Mã 201111: Kíp 2 ngày 07-11-2026 tại D9-101", "2. Mã 206811: Kíp 1 ngày 05-01-2027 tại D9-204"], ["0"], [], [], ["-"]],
]


def test_exams_are_a_table_of_their_own_soonest_first():
    classes = portal_timetable.parse(HEADERS, EXAM_ROWS)
    assert not any(row["issues"] for row in classes)
    assert [len(row["changes"]) for row in classes] == [1, 0, 0]
    text = portal_timetable.render(classes)
    table = text[text.index("**Lịch thi trên QLĐT**"):].split("\n\n")[1].splitlines()
    assert table == [
        "| Môn | Lớp | Ngày thi | Kíp | Phòng | Mã thi |", "|---|---|---|---|---|---|",
        "| MI1131 Giải tích III | 176385 | T3 05/01/2027 | 1 | D9-204 | 206811 |",
        "| SSH1151 Tư tưởng Hồ Chí Minh | 175613 | CN 10/01/2027 | 1 | D5-504 | 205955 |",
        "| IT2030 Technical Writing and Presentation | 172899 | T2 18/01/2027 | 3 | D5-302 | 207962 |"]
    assert "(1 buổi thi đã qua không hiện.)" in text and "201111" not in text
    changes = text[text.index("đã qua không hiện"):]
    assert "Lịch thi:" not in text and "Mã 205955" not in changes and "không đọc được" not in text


def test_an_exam_on_the_day_itself_is_shown_and_no_exam_shows_no_table(monkeypatch):
    monkeypatch.setattr(portal_timetable, "now_local", lambda: datetime(2027, 1, 18, 20, 0, tzinfo=TZ))
    text = portal_timetable.render(portal_timetable.parse(HEADERS, EXAM_ROWS))
    assert "| 172899 | T2 18/01/2027 | 3 |" in text and "(3 buổi thi đã qua không hiện.)" in text
    assert "Lịch thi" not in portal_timetable.render(portal_timetable.parse(HEADERS, ROWS))


@pytest.mark.parametrize("line", ["Kíp 1 ngày 10-01-2027 tại D5-504", "Mã 205955: Kíp 1 ngày 31-02-2027 tại D5-504",
                                  "Mã 205955: chưa xếp phòng"])
def test_an_exam_line_it_does_not_know_is_told_not_guessed(line):
    (row,) = portal_timetable.parse(HEADERS, [[["1"], ["Giải tích", "700001 - MI1111 (LT+BT)"], [], [], ["Lịch thi:", line]]])
    assert row["exams"] == [] and row["issues"] == [f"lịch thi “{line}” không đọc được"]


def test_an_exam_without_a_room_keeps_its_day():
    (row,) = portal_timetable.parse(HEADERS, [[["1"], ["Giải tích", "700001 - MI1111 (LT+BT)"], [], [],
                                               ["Lịch thi:", "Mã 205955: Kíp 1 ngày 10-01-2027", "Thay đổi:", "1. Đổi phòng"]]])
    assert row["exams"][0]["room"] is None and row["changes"] == ["1. Đổi phòng"]


# --- update from QLĐT (the old «/tkb qldt cập nhật»): the classes already in the calendar fixed from QLĐT ------------------------------------

def changed_read(room="D9-201", cancel="1. Buổi học ngày 22-12-2026, từ 10:15 đến 11:45 tại D3-101 nghỉ (Lí do: x)",
                 drop=None):
    rows = [[list(cell) for cell in row] for row in ROWS if not (drop and drop in row[1][1])]
    for row in rows:
        if "172188" in row[1][1]:
            row[4] = ["Sáng T3, Tuần: 3-19", "Tiết 5 - 6 [10:15 - 11:45]", room, "Kỳ AB"] + (["Thay đổi:", cancel] if cancel else [])
    return {**READ, "rows": rows}


def put_in_calendar(http, session):
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        draft = into_calendar(session)
    card = next(action for action in draft["actions"] if action["type"] == "confirm_draft")
    say(http, session, "Xác nhận", control="confirm", draft_id=card["draft_id"], draft_hash=card["draft_hash"])
    return {event["class_code"]: event for event in calendar_store.all_events()}


def test_update_fixes_a_room_and_a_new_cancellation_only_after_the_button(http):
    session = str(uuid4())
    before = put_in_calendar(http, session)
    with patch.object(qldt_portal.portal, "run", return_value=changed_read()) as run:
        draft = refresh(session)
    run.assert_called_once_with("my_timetable")                          # a fresh read, not the one kept
    assert draft["task_status"] == "awaiting_confirmation", draft["answer"]
    assert "theo thời khóa biểu trên QLĐT" in draft["answer"]
    assert "phòng D3-101 → D9-201" in draft["answer"] and "không nhắc buổi 22/12 (nghỉ theo QLĐT)" in draft["answer"]
    assert "172190" not in draft["answer"] and "175613" not in draft["answer"]   # unchanged on QLĐT: not in the draft
    assert {code: event.get("room") for code, event in
            ((event["class_code"], event) for event in calendar_store.all_events())}["172188"] == "D3-101"
    card = next(action for action in draft["actions"] if action["type"] == "confirm_draft")
    done = say(http, session, "Xác nhận", control="confirm", draft_id=card["draft_id"], draft_hash=card["draft_hash"])
    assert "Đã sửa lịch nhắc của lớp theo thời khóa biểu trên QLĐT" in done["answer"], done["answer"]
    saved = {event["class_code"]: event for event in calendar_store.all_events()}
    assert saved["172188"]["room"] == "D9-201" and saved["172188"]["id"] == before["172188"]["id"]
    assert "2026-12-22T10:15:00+07:00" in saved["172188"]["excluded_starts"]
    assert saved["172190"] == before["172190"]


def test_update_with_nothing_changed_drafts_nothing(http):
    session = str(uuid4())
    put_in_calendar(http, session)
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        answer = refresh(session)
    assert "Không có lịch nhắc nào của lớp cần sửa theo thời khóa biểu trên QLĐT" in answer["answer"]
    assert not any(action["type"] == "confirm_draft" for action in answer["actions"])


def test_update_names_a_class_gone_from_qldt_and_does_not_delete_it(http):
    session = str(uuid4())
    put_in_calendar(http, session)
    with patch.object(qldt_portal.portal, "run", return_value=changed_read(drop="175613")):
        draft = refresh(session)
    assert "175613: không còn trong thời khóa biểu trên QLĐT" in draft["answer"], draft["answer"]
    assert "175613" in {event["class_code"] for event in calendar_store.all_events()}


def test_update_without_a_sign_in_changes_nothing(http):
    session = str(uuid4())
    before = put_in_calendar(http, session)
    with patch.object(qldt_portal.portal, "run", return_value={"status": "authentication_required"}):
        answer = refresh(session)
    assert "chưa thấy bạn đăng nhập" in answer["answer"]
    assert not any(action["type"] == "confirm_draft" for action in answer["actions"])
    assert {event["class_code"]: event for event in calendar_store.all_events()} == before


def test_the_agent_refresh_draft_needs_a_read_first():
    with pytest.raises(ToolRetry):
        agent_tools.draft_portal_refresh(agent_tools.NoArguments())
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        agent_tools.read_portal(agent_tools.NoArguments())
    made = agent_tools.draft_portal_refresh(agent_tools.NoArguments())
    assert made.intent.action == "calendar_update" and made.intent.query == "class_refresh_from_qldt"
