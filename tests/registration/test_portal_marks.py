"""Điểm từng môn (gồm cả học lại) đọc từ ctt-sis, chỉ đọc; bản nháp lưu điểm vào hồ sơ học tập, chỉ ghi sau khi sinh
viên xác nhận. Các dòng theo script chủ dự án gửi ngày 2026-12-09.

Lệnh «/tiendo điểm» và «/tiendo lưu điểm» đã bỏ (chủ dự án, 2026-12-11): điểm đọc bằng code của tool ``get_marks``,
bản nháp lưu điểm là tool ``draft_save_marks`` của vòng agent; test đưa bản nháp của tool qua TaskAgent (``save_marks``)."""
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import chat_store
from app.core.chat import api as chat_api
from app.core.chat import commands
from app.core.tasks import task_agent
from app.core.skills.api import ToolRetry, ToolStop
from app.core.tasks.intent_schema import Intent
from app.main import app
from app.schemas import ChatRequest
from app.skill_runtime.academic_progress import agent_tools, portal_marks, portal_summary
from app.skill_runtime.academic_registration import qldt_portal, sis_pages
from mcp_servers.services.study_profile import private_graph
from tests.registration.test_class_table import TABLE


def row(semester, code, name, credits, letter, qt=7.5, exam=6.0, class_id="123456"):
    return {"semester": semester, "code": code, "name": name, "credits": credits, "class_id": class_id,
            "score_process": qt, "score_exam": exam, "letter": letter}


RECORDS = [
    row("20221", "MI1114", "Giải tích I", 3, "F", 4.0, 2.0),
    row("20221", "IT1110", "Tin học đại cương", 4, "B+"),
    row("20231", "MI1114", "Giải tích I", 3, "C+"),
    row("20241", "MI1114", "Giải tích I", 3, "B"),
    row("20251", "IT3080", "Mạng máy tính", 3, None, None, None),
    row("20251", "PE1014", "Lý luận thể dục thể thao", 1, "R"),
    row("Tổng", "", "", None, None),
]
READ = {"status": "finished", "records": RECORDS}


@pytest.fixture(autouse=True)
def fresh():
    portal_marks._last.clear()
    yield
    portal_marks._last.clear()


@pytest.fixture
def http():
    with TestClient(app) as client:
        yield client


def say(http, session, text, **extra):
    response = http.post("/v1/chat", json={"question": text, "session_id": session, "request_id": str(uuid4()), **extra})
    assert response.status_code == 200, response.text
    return response.json()


def marks():
    """What the old «/tiendo điểm» ran: the marks per course on ctt-sis, read only."""
    text, status = portal_marks.command_answer()
    return {"answer": text, "task_status": status}


def save_marks(session):
    """The agent loop's draft_save_marks on the read of a moment ago, its draft through the TaskAgent as the loop hands
    it over; nothing is written before the confirmation."""
    try:
        intent = agent_tools.draft_save_marks(agent_tools.NoArguments()).intent
    except (ToolRetry, ToolStop) as stopped:
        intent = Intent(action="clarify", clarification=str(stopped))
    request = ChatRequest(question="lưu điểm vào hồ sơ", session_id=session, request_id=str(uuid4()))
    token = task_agent.FORCED_INTENT.set(intent)
    try:
        result = task_agent.agent.handle(request)
    finally:
        task_agent.FORCED_INTENT.reset(token)
    return result.model_dump(mode="json")


def test_tiendo_is_no_longer_a_command():
    assert commands.parse("/tiendo điểm") is None and commands.parse("/tiendo lưu điểm") is None


def node_count():
    with private_graph.connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM nodes").fetchone()[0]


def test_rows_are_read_and_a_row_of_another_shape_is_left_out():
    attempts, skipped = portal_marks.parse(RECORDS)
    assert len(attempts) == 6 and skipped == 1
    tries = portal_marks.by_course(attempts)["MI1114"]
    assert [item.semester for item in tries] == ["20221", "20231", "20241"]
    assert portal_marks.best(tries).letter == "B" and portal_marks.best(tries).semester == "20241"
    assert portal_marks.best(portal_marks.by_course(attempts)["PE1014"]) is None, "R is not a letter of the scale"
    assert tries[0].process == Decimal("4.0") and tries[0].credits == Decimal(3)


def test_the_best_of_equal_letters_is_the_latest():
    attempts, _ = portal_marks.parse([row("20221", "IT1110", "Tin", 4, "B"), row("20231", "IT1110", "Tin", 4, "B")])
    assert portal_marks.best(attempts).semester == "20231"


@pytest.mark.parametrize("records", [[row("abc", "IT1110", "x", 3, "A")], [row("20221", "Giải tích", "x", 3, "A")]])
def test_a_page_with_no_readable_row_is_not_used(records):
    with pytest.raises(portal_marks.PortalData):
        portal_marks.parse(records)


def test_tiendo_diem_shows_every_attempt_and_the_retakes(http):
    before = node_count()
    with patch.object(qldt_portal.portal, "run", return_value=READ) as run:
        result = marks()
    run.assert_called_once_with("course_marks")
    answer = result["answer"]
    assert "| 20241 | MI1114 | Giải tích I | 3 | 123456 | 7,5 | 6 | B | lần 3/3, cao nhất |" in answer
    assert "| 20221 | MI1114 | Giải tích I | 3 | 123456 | 4 | 2 | F | lần 1/3 |" in answer
    assert "MI1114 (20221 F → 20231 C+ → 20241 B)" in answer
    assert "Chưa có điểm chữ trong thang A+–F: IT3080, PE1014" in answer and "1 dòng không đúng dạng" in answer
    assert answer.index("| 20251 |") < answer.index("| 20221 |"), "newest term first"
    assert portal_marks.SAVE_HINT in answer and node_count() == before, "reading saves nothing"
    assert "/tiendo" not in answer, "no removed command in the hint"


def test_tiendo_diem_waits_for_the_sign_in_then_says_so():
    with patch.object(qldt_portal.portal, "run", return_value={"status": "authentication_required"}) as run:
        answer = marks()["answer"]
    assert run.call_count == 2 and run.call_args.args[:2] == ("course_marks", qldt_portal.SIGN_IN_WAIT)
    assert "chưa thấy bạn đăng nhập" in answer and "|" not in answer


def test_plain_tiendo_still_reads_only_the_summary():
    with patch.object(qldt_portal.portal, "run", return_value={"status": "unavailable"}) as run:
        portal_summary.command_answer()
    assert [call.args[0] for call in run.call_args_list] == ["aggregate_result"]


def test_the_marks_are_saved_only_after_the_confirmation(http):
    session = str(uuid4())
    with patch.object(qldt_portal.portal, "run", return_value=READ) as run:
        marks()
        draft = save_marks(session)
    assert run.call_count == 1, "the read of a moment ago is used, the site is not opened again"
    assert draft["task_status"] == "awaiting_confirmation", draft["answer"]
    preview = draft["answer"]
    assert "điểm đọc từ ctt-sis, mỗi môn lấy lần điểm cao nhất" in preview and "Thêm mới (2 môn)" in preview
    assert "| MI1114 | Giải tích I | 3 | B |" in preview and "| IT1110 | Tin học đại cương | 4 | B+ |" in preview
    assert "IT3080" not in preview and "chưa rõ" not in preview
    assert private_graph.node("course:MI1114") is None, "nothing written before the confirmation"
    card = next(action for action in draft["actions"] if action["type"] == "confirm_draft")
    done = say(http, session, "Chốt", control="confirm", draft_id=card["draft_id"], draft_hash=card["draft_hash"])
    assert done["task_status"] == "done", done["answer"]
    saved = private_graph.node("course:MI1114")["data"]
    assert saved["grade"] == "B" and Decimal(saved["credits"]) == 3 and saved["title"] == "Giải tích I"
    assert private_graph.node("course:IT1110")["data"]["grade"] == "B+"
    assert private_graph.node("course:IT3080") is None and private_graph.node("course:PE1014") is None


def test_a_class_table_the_chat_still_holds_is_not_part_of_the_saved_marks():
    """The chat keeps an attached file after an answer: the marks draft names ctt-sis, and takes no class from the file."""
    session, attachment = str(uuid4()), str(uuid4())
    chat_store.put_attachment(session, attachment, TABLE)
    chat_store.put_state(session, {"attachment_id": attachment})
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        marks()
        preview = save_marks(session)["answer"]
    assert "điểm đọc từ ctt-sis" in preview and "ảnh/tệp" not in preview and "Thêm mới (2 môn)" in preview
    assert chat_store.get_state(session)["pending"]["intent"]["events"] == []


def test_saving_without_a_readable_page_writes_nothing():
    before = node_count()
    with patch.object(qldt_portal.portal, "run", return_value={"status": "unavailable"}):
        marks()
        with pytest.raises(ToolRetry, match="get_marks"):  # no read to save: the model is told to read first
            agent_tools.draft_save_marks(agent_tools.NoArguments())
        result = save_marks(str(uuid4()))
    assert result["task_status"] != "awaiting_confirmation"
    assert node_count() == before


def test_the_agent_loop_has_the_save_draft_tool():
    from skills import registry
    tool = next(tool for tool in registry.BY_ID["academic-progress"].agent_tools if tool.name == "draft_save_marks")
    assert tool.drafts


# --- the tab while ctt-sis redirects to the sign-in (QldtPortal._course_marks) ---------------------------------------

class Tab:
    """A tab that goes through the given URLs, one per poll; asking it anything while it is between pages fails."""

    def __init__(self, urls, records=RECORDS):
        self.urls, self.records, self.gotos = list(urls), records, 0
        self.url = self.urls.pop(0)

    def set_default_timeout(self, ms): pass
    def bring_to_front(self): pass
    def close(self): pass
    def wait_for_selector(self, selector, **kwargs): pass

    def goto(self, url, **kwargs):
        self.gotos += 1
        if self.url == "between":
            raise RuntimeError('page.goto: Navigation to "%s" is interrupted by another navigation' % url)
        if "ctt-sis" in self.url and "login" not in self.url.lower():
            self.url = url  # past the sign-in: the marks page opens

    def locator(self, selector):
        tab = self

        class Found:
            def count(self):
                if tab.url == "between":
                    raise RuntimeError("Execution context was destroyed, most likely because of a navigation")
                return 0
        return Found()

    def wait_for_timeout(self, ms):
        if self.urls:
            self.url = self.urls.pop(0)

    def evaluate(self, script):
        return {"count": len(self.records), "records": self.records}


def open_tab(tab):
    page = type("Page", (), {"context": type("Context", (), {"new_page": lambda self: tab})()})()
    return patch.object(qldt_portal.QldtPortal, "_browser_page", lambda self: page)


def test_a_redirect_to_the_sign_in_is_not_an_error():
    tab = Tab(["between"])
    with open_tab(tab):
        assert qldt_portal.QldtPortal()._course_marks() == {"status": "authentication_required"}


def test_the_marks_are_read_once_the_student_is_past_the_sign_in():
    tab = Tab(["between", "https://login.microsoftonline.com/x", "between",
               "https://ctt-sis.hust.edu.vn/Account/Login.aspx", "https://ctt-sis.hust.edu.vn/Default.aspx"])
    with open_tab(tab), patch.object(sis_pages.time, "sleep"):
        result = qldt_portal.QldtPortal()._course_marks(60)
    assert result == {"status": "finished", "records": RECORDS}
    assert tab.url == sis_pages.MARKS_URL and tab.gotos == 2


def test_a_site_that_cannot_be_reached_is_still_an_error():
    tab = Tab(["about:blank"])
    tab.goto = lambda url, **kwargs: (_ for _ in ()).throw(RuntimeError("page.goto: net::ERR_NAME_NOT_RESOLVED"))
    with open_tab(tab), pytest.raises(RuntimeError):
        qldt_portal.QldtPortal()._course_marks()


def test_a_mark_other_than_the_saved_one_needs_chot_thay_the():
    private_graph.parse_and_index_document({"facts": [{"code": "MI1114", "grade": "C", "credits": 3}]})
    with patch.object(qldt_portal.portal, "run", return_value=READ):
        marks()
        preview = save_marks(str(uuid4()))["answer"]
    assert "• MI1114: điểm: đã lưu C → mới B" in preview and "Bấm «Chốt thay thế (một lần)» bên dưới" in preview
    assert "Thêm mới (1 môn)" in preview and "| MI1114 |" not in preview
    assert "Trang ghi 0 tín chỉ" not in preview


# --- the window is closed after a read (QldtPortal._operate; chủ dự án 2026-12-09: "đóng thì đóng hết") -------------

def operate(portal, operation, status, *, raises=False):
    def step(*args):
        if raises:
            raise qldt_portal.PortalMismatch("x")
        return {"status": status}
    with patch.object(portal, "_" + operation, side_effect=step, create=True), \
            patch.object(portal, "_drop_browser") as drop:
        try:
            portal._operate(operation)
        except qldt_portal.PortalMismatch:
            pass
    return drop.called


@pytest.mark.parametrize("operation", sorted(qldt_portal.READ_ONLY))
def test_the_window_closes_after_a_read(operation):
    assert operate(qldt_portal.QldtPortal(), operation, "finished")
    assert operate(qldt_portal.QldtPortal(), operation, None, raises=True), "a page it did not know: closed too"


def test_the_window_stays_while_the_student_is_to_sign_in():
    assert not operate(qldt_portal.QldtPortal(), "course_marks", "authentication_required")


def test_the_window_stays_while_a_registration_waits_in_it():
    portal = qldt_portal.QldtPortal()
    assert not operate(portal, "prepare", "captcha_required") and portal.holding
    assert not operate(portal, "course_marks", "finished"), "the reCAPTCHA dialog is not closed by a read"
    assert not operate(portal, "submit", "finished") and not portal.holding
    assert operate(portal, "course_marks", "finished")
