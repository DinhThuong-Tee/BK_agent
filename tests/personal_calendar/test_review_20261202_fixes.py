"""Review 2026-12-02: "không ghi đè" is not consent to overwrite Google, a cancelled class's calendar entries get a
removal draft that waits for 'chốt', and a damaged timetable file is explained instead of failing the turn."""
import io
import zipfile
from datetime import timedelta
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest

from app import chat_store
from app.core.tasks import intents as task_intents
from app.core.tasks.task_agent import TaskAgent
from app.core.tasks.helpers import reply
from app.core.tasks.intent_schema import Intent
from app.schemas import ChatRequest
from app.skill_runtime.academic_registration import task_registration
from mcp_servers.services.academic_registration import timetable
from app.skill_runtime.connections import google_calendar as google
from app.skill_runtime.personal_calendar import google_mirror
from app.skill_runtime.personal_calendar import telegram_calendar as tg
from app.skill_runtime.personal_calendar.task_calendar import CalendarTaskMixin
from mcp_servers.services.study_profile import private_graph
from mcp_servers.services.timetable_lookup import lookup


class Agent(CalendarTaskMixin):
    pass


def reminder(**extra):
    return {"id": str(uuid4()), "title": "Đi tắm", "room": "", "status": "confirmed", "category": "personal",
            "day": "2026-12-08", "start": "19:15:00", "end": "19:45:00", "reminder_minutes": 15, **extra}


# --- 1. "ghi đè lên Google" -------------------------------------------------------------------------------------

def asked(state, at=None):
    """state after keep_google_overwrite asked about one reminder edited on Google."""
    saved = reminder(google_copy=True, google_etag='"v1"')
    with patch.object(google_mirror, "now_local", return_value=at or google_mirror.now_local()):
        note = Agent.keep_google_overwrite(state, [{"id": saved["id"], "title": "Đi tắm"}])
    assert "ghi đè lên Google" in note
    return saved


@pytest.mark.parametrize("question", ["không ghi đè", "Đừng ghi đè nhé", "chưa cần ghi đè đâu", "khỏi ghi đè",
                                      "ko ghi de", "dung ghi de", "không, đừng ghi đè lên Google"])
def test_a_negated_overwrite_keeps_the_google_version(question):
    state = {}
    saved = asked(state)
    intent = Intent(action="clarify", clarification="?")
    Agent().before_intent(intent, state, question, "")
    assert intent.action == "resume"
    with patch.object(tg, "all_events", return_value=[saved]), patch.object(google, "publish_chat_events") as publish:
        answer = Agent().resume_idle(state)
    publish.assert_not_called()
    assert "giữ nguyên" in answer.answer
    assert google_mirror.GOOGLE_OVERWRITE not in state
    assert google_mirror.GOOGLE_OVERWRITE_NOW not in state


@pytest.mark.parametrize("question", ["ghi đè lên Google", "đúng rồi, ghi đè đi", "Ghi đè", "ok ghi de luon"])
def test_an_affirmed_overwrite_is_consent(question):
    state = {}
    asked(state)
    assert Agent.overwrite_answer(state, question) == "yes"


@pytest.mark.parametrize("question", ["ghi đều đặn", "giữ nguyên", "xem lịch tuần này"])
def test_other_messages_do_not_answer_the_question(question):
    state = {}
    asked(state)
    assert Agent.overwrite_answer(state, question) is None
    assert google_mirror.GOOGLE_OVERWRITE in state


def test_the_question_expires_after_15_minutes():
    state = {}
    asked(state, at=google_mirror.now_local() - timedelta(minutes=16))
    intent = Intent(action="clarify", clarification="?")
    with patch.object(google, "publish_chat_events") as publish:
        Agent().before_intent(intent, state, "ghi đè lên Google", "")
        assert intent.action == "clarify"
        assert Agent().resume_idle(state) is None
    publish.assert_not_called()
    assert google_mirror.GOOGLE_OVERWRITE not in state


def test_a_question_saved_without_a_time_is_not_consent():
    state = {google_mirror.GOOGLE_OVERWRITE: [{"id": str(uuid4()), "title": "Đi tắm"}]}  # shape before 2026-12-02
    assert Agent.overwrite_answer(state, "ghi đè lên Google") is None
    assert google_mirror.GOOGLE_OVERWRITE not in state


def test_a_stale_question_writes_nothing_even_when_confirmed():
    state = {}
    asked(state, at=google_mirror.now_local() - timedelta(minutes=20))
    state[google_mirror.GOOGLE_OVERWRITE_NOW] = True
    with patch.object(google, "publish_chat_events") as publish:
        answer = Agent().resume_idle(state)
    publish.assert_not_called()
    assert "chưa ghi gì lên Google" in answer.answer


# --- 2. Cancelled class → removal draft → 'chốt' ----------------------------------------------------------------

class FakePortal:
    """prepare → reCAPTCHA; submit → the portal's result table says the class is cancelled."""

    def __init__(self):
        self.calls = []

    def run(self, step, codes, operation, term=None):
        self.calls.append((step, list(codes), operation))
        if step == "prepare":
            return {"status": "captcha_required", "codes": list(codes)}
        return {"status": "finished", "results": [{"code": code, "status": "cancelled"} for code in codes]}

    def close(self):
        pass


@pytest.fixture
def chat(tmp_path):
    session = uuid4()
    agent = TaskAgent()
    portal = FakePortal()
    with patch.object(timetable, "FOLDER", tmp_path / "tkb"), patch.object(task_registration, "portal", portal):
        def ask(intent, text):
            pending = chat_store.get_state(str(session)).get("pending")
            draft_id = pending["id"] if intent.get("action") in {"confirm", "cancel"} and pending else None
            with patch.object(task_intents, "extract", return_value=Intent.model_validate(intent)):
                return agent.handle(ChatRequest(question=text, session_id=session, request_id=uuid4(), draft_id=draft_id))
        ask.session = session
        ask.portal = portal
        yield ask


def class_entries():
    """A Telegram reminder and a Google-only event for class 100001, and a reminder for another class."""
    mine = reminder(title="Học IT3083 lớp 100001", class_code="100001", category="study", event_kind="class")
    other = reminder(title="Học IT3080 lớp 100002", class_code="100002", category="study", event_kind="class")
    tg.save_events([mine, other])
    on_google = reminder(title="Học IT3083 lớp 100001 (Google)", class_code="100001", category="study",
                         event_kind="class", day="2026-12-09")
    private_graph.index_event(on_google, source="google-confirmed")
    return mine, other, on_google


def cancel_on_portal(ask):
    draft = ask({"action": "class_register", "registration_operation": "cancel",
                 "registrations": [{"class_code": "100001"}]}, "Hủy lớp 100001")
    assert draft.task_status == "awaiting_confirmation", draft.answer
    waiting = ask({"action": "confirm"}, "Chốt")
    assert waiting.task_status == "waiting", waiting.answer
    return ask({"action": "resume"}, "Tiếp tục")


def test_cancelled_class_drafts_the_removal_and_chot_removes_it(chat):
    mine, other, on_google = class_entries()
    google_id = "sr" + on_google["id"].replace("-", "")
    with patch.object(google, "resolve_private_events", side_effect=AssertionError("no Google read before 'chốt'")), \
            patch.object(google, "remove_calendar_events", side_effect=AssertionError("nothing removed before 'chốt'")):
        receipt = cancel_on_portal(chat)
    assert receipt.task_status == "awaiting_confirmation", receipt.answer
    assert "100001: đã hủy" in receipt.answer
    assert "Học IT3083 lớp 100001" in receipt.answer and "Học IT3080" not in receipt.answer
    assert "Chưa gỡ lịch nào" in receipt.answer
    card = next(action for action in receipt.actions if action.get("type") == "confirm_draft")
    assert card["confirm_label"] == "Xác nhận xóa" and card["danger"]
    assert {event["id"] for event in tg.all_events()} == {mine["id"], other["id"]}  # nothing removed yet

    token = Mock()
    token.is_file.return_value = True
    resolved = [{"id": google_id, "title": on_google["title"], "etag": '"e1"'}]
    with patch.object(google, "TOKEN_FILE", token), \
            patch.object(google, "resolve_private_events", return_value=resolved) as resolve, \
            patch.object(google, "remove_calendar_events",
                         return_value=[{"id": google_id, "title": on_google["title"], "status": "deleted"}]) as remove:
        done = chat({"action": "confirm"}, "Chốt")
    assert done.task_status == "done", done.answer
    resolve.assert_called_once()
    remove.assert_called_once_with(resolved)
    assert [event["id"] for event in tg.all_events()] == [other["id"]]
    assert on_google["id"] not in {event["id"] for event in private_graph.schedule()}
    assert mine["id"] not in {event["id"] for event in private_graph.schedule()}
    assert "Đã gỡ lịch của lớp đã hủy" in done.answer
    assert chat_store.get_state(str(chat.session)).get("pending") is None


def test_refusing_the_removal_keeps_the_entries(chat):
    mine, other, _ = class_entries()
    cancel_on_portal(chat)
    with patch.object(google, "remove_calendar_events") as remove:
        refused = chat({"action": "cancel"}, "Hủy")
    remove.assert_not_called()
    assert "Đã hủy bản nháp" in refused.answer
    assert {event["id"] for event in tg.all_events()} == {mine["id"], other["id"]}


def test_a_reminder_changed_after_the_draft_is_not_removed(chat):
    mine, other, on_google = class_entries()
    private_graph.remove_event(on_google["id"])  # only the reminder this time: no Google sign-in needed
    cancel_on_portal(chat)
    tg.save_events([{**mine, "title": "Học bù IT3083"}], update=True)
    done = chat({"action": "confirm"}, "Chốt")
    assert done.task_status == "done", done.answer
    assert "Không gỡ vì đã đổi sau khi lập bản nháp" in done.answer
    assert {event["id"] for event in tg.all_events()} == {mine["id"], other["id"]}


def test_a_cancelled_class_without_calendar_entries_is_just_the_receipt(chat):
    receipt = cancel_on_portal(chat)
    assert receipt.task_status == "done", receipt.answer
    assert chat_store.get_state(str(chat.session)).get("pending") is None


def test_registration_alone_reports_the_receipt_unchanged():
    state = {}
    answer = task_registration.reply("Kết quả", "done")
    mixin = task_registration.RegistrationTaskMixin()
    assert mixin.class_removal_offer(state, [{"code": "100001", "status": "cancelled"}], None, answer) is answer
    assert "pending" not in state


# --- 3. A damaged timetable file --------------------------------------------------------------------------------

def zip_without_workbook():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as book:
        book.writestr("xl/other.xml", "<x/>")
    return buffer.getvalue()


def zip_with_broken_xml():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as book:
        book.writestr("xl/workbook.xml", "<workbook><sheets>")
    return buffer.getvalue()


@pytest.mark.parametrize("content, reason", [(b"not a zip at all", "không phải .xlsx hợp lệ"),
                                             (zip_without_workbook(), "thiếu phần cần thiết"),
                                             (zip_with_broken_xml(), "XML trong tệp bị lỗi")])
def test_a_damaged_xlsx_is_named_not_raised(tmp_path, content, reason):
    folder = tmp_path / "tkb"
    folder.mkdir()
    (folder / "tkb-20261.xlsx").write_bytes(content)
    assert timetable.load(folder) == ([], "tkb-20261.xlsx")
    assert timetable.load(folder, "20261") == ([], "tkb-20261.xlsx")  # the name still gives the term
    note = timetable.unreadable_note(folder=folder)
    assert "tkb-20261.xlsx" in note and reason in note
    text, status = lookup.answer("IT3083", folder)
    assert status == "needs_information" and "tkb-20261.xlsx" in text and reason in text


def test_a_csv_with_a_nul_byte_is_named(tmp_path):
    folder = tmp_path / "tkb"
    folder.mkdir()
    (folder / "tkb.csv").write_bytes(b"Ma_lop,Ma_HP\n1\x0023,IT3083\n")
    assert timetable.load(folder) == ([], "tkb.csv")
    assert "tkb.csv" in timetable.unreadable_note(folder=folder)


def test_the_timetable_lookup_explains_a_damaged_file(tmp_path):
    folder = tmp_path / "tkb"
    folder.mkdir()
    (folder / "tkb-20261.xlsx").write_bytes(b"PK\x03\x04 truncated")
    with patch.object(timetable, "FOLDER", folder):
        answer = reply(*lookup.answer("IT3083"))  # what the old «/tkb IT3083» ran
    assert answer.task_status == "needs_information"
    assert "tkb-20261.xlsx" in answer.answer and "không đọc được" in answer.answer


def test_registration_with_a_damaged_file_still_drafts_and_says_why(chat, tmp_path):
    folder = tmp_path / "tkb"
    folder.mkdir()
    (folder / "tkb-20261.xlsx").write_bytes(b"not a zip at all")
    draft = chat({"action": "class_register", "registrations": [{"class_code": "174411"}]}, "Đăng ký lớp 174411")
    assert draft.task_status == "awaiting_confirmation", draft.answer
    assert "tkb-20261.xlsx" in draft.answer and "không phải .xlsx hợp lệ" in draft.answer
    by_course = chat({"action": "class_register", "registrations": [{"course_code": "IT3083"}]}, "Đăng ký lớp cho IT3083")
    assert by_course.task_status == "needs_information"
    assert "tkb-20261.xlsx" in by_course.answer
