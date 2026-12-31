"""One confirmation mechanism with buttons (Phase 5 of docs/lich_su/improvement_plan.md, §2.4)."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from app import chat_store
from app.agent import confirmations
from app.core.tasks.task_agent import TaskAgent
from app.core.tasks.intent_schema import Intent
from app.schemas import ChatAction, ChatRequest, ChatResponseOut
from app.skill_runtime.connections import google_calendar
from mcp_servers.services.study_profile import private_graph
from tests.agent.fake_writer import intent_is
from tests.agent.fake_writer import deciding

NOW = datetime.fromisoformat("2026-10-22T10:00:00+07:00")
REMOTE = {"id": "remote-1", "title": "Viết báo cáo", "start": {"dateTime": "2026-10-23T14:00:00+07:00"},
          "etag": "v1", "local_id": None}


class ButtonConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.patches = [patch.object(chat_store, "DB_PATH", root / "chat.sqlite3"),
                        patch.object(chat_store, "postgres_url", return_value=""),
                        patch("app.core.tasks.task_agent.DEFAULT_CALENDAR_PROVIDER", "google"),
                        patch("app.core.tasks.task_agent.now_local", return_value=NOW),
                        patch.object(private_graph, "DB_PATH", root / "graph.sqlite3"),
                        patch.object(google_calendar, "TOKEN_FILE", root / "token.bin"),
                        patch.object(google_calendar, "read_calendar", return_value=[REMOTE])]
        for item in self.patches:
            item.start()
        google_calendar.TOKEN_FILE.write_bytes(b"test-only")
        self.agent, self.session = TaskAgent(), uuid4()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def say(self, text, intent=None, **fields):
        request = ChatRequest(question=text, session_id=self.session, request_id=uuid4(), **fields)
        with intent_is(Intent.model_validate(intent or {"action": "clarify"})), deciding() as model:
            return self.agent.handle(request), model

    def draft(self):
        result, _ = self.say("Xóa lịch báo cáo", {"action": "calendar_delete", "query": "báo cáo"})
        self.assertEqual(result.task_status, "awaiting_confirmation")
        return next(action for action in result.actions if action["type"] == "confirm_draft")

    def test_the_draft_action_carries_hash_label_and_danger(self):
        action = self.draft()
        pending = chat_store.get_state(str(self.session))["pending"]
        self.assertEqual(action["draft_id"], pending["id"])
        self.assertEqual(action["draft_hash"], confirmations.draft_hash(pending))
        self.assertEqual((action["confirm_label"], action["danger"]), ("Xác nhận xóa", True))
        TypeAdapter(ChatAction).validate_python(action)

    def test_button_confirms_exactly_the_shown_draft_without_the_model(self):
        action = self.draft()
        deleted = [{"id": "remote-1", "title": "Viết báo cáo", "status": "deleted"}]
        with patch.object(google_calendar, "remove_calendar_events", return_value=deleted) as remove:
            result, model = self.say("Xác nhận", control="confirm", draft_id=action["draft_id"],
                                       draft_hash=action["draft_hash"])
        self.assertEqual(result.task_status, "done")
        model.assert_not_called()
        self.assertEqual([event["id"] for event in remove.call_args.args[0]], ["remote-1"])

    def test_a_hash_from_another_draft_is_refused_and_the_draft_kept(self):
        action = self.draft()
        with patch.object(google_calendar, "remove_calendar_events") as remove:
            result, _ = self.say("Xác nhận", control="confirm", draft_id=action["draft_id"], draft_hash="0" * 64)
        remove.assert_not_called()
        self.assertEqual(result.task_status, "needs_information")
        self.assertIn("đã thay đổi", result.answer)
        self.assertEqual(chat_store.get_state(str(self.session))["pending"]["id"], action["draft_id"])

    def test_cancel_button(self):
        action = self.draft()
        with patch.object(google_calendar, "remove_calendar_events") as remove:
            result, model = self.say("Hủy", control="cancel", draft_id=action["draft_id"])
        model.assert_not_called()
        remove.assert_not_called()
        self.assertIn("Đã hủy", result.answer)
        self.assertIsNone(chat_store.get_state(str(self.session))["pending"])

    def test_typed_confirmation_without_hash_still_works(self):
        action = self.draft()
        deleted = [{"id": "remote-1", "title": "Viết báo cáo", "status": "deleted"}]
        with patch.object(google_calendar, "remove_calendar_events", return_value=deleted):
            result, _ = self.say("chốt", {"action": "confirm"}, draft_id=action["draft_id"])
        self.assertEqual(result.task_status, "done")

    def test_an_expired_draft_is_dropped(self):
        action = self.draft()
        with patch("app.core.tasks.task_agent.now_local", return_value=NOW + timedelta(minutes=16)), \
             patch.object(google_calendar, "remove_calendar_events") as remove:
            result, _ = self.say("Xác nhận", control="confirm", draft_id=action["draft_id"],
                                 draft_hash=action["draft_hash"])
        remove.assert_not_called()
        self.assertIn("hết hạn", result.answer)

    # The card keeps what became of its draft (web/src/cards/ConfirmCard.tsx), also in the reopened conversation.
    def closed(self, result):
        saved = chat_store.transcript(str(self.session))[-1]["payload"]["closed_draft"]
        shown = result.closed_draft.model_dump() if result.closed_draft else None
        self.assertEqual(saved, shown)
        return shown

    def test_an_allowed_draft_is_recorded_with_the_time_it_was_allowed(self):
        action = self.draft()
        deleted = [{"id": "remote-1", "title": "Viết báo cáo", "status": "deleted"}]
        with patch.object(google_calendar, "remove_calendar_events", return_value=deleted):
            result, _ = self.say("Cho phép một lần", control="confirm", draft_id=action["draft_id"], draft_hash=action["draft_hash"])
        self.assertEqual(self.closed(result), {"draft_id": action["draft_id"], "status": "done", "at": NOW.isoformat()})

    def test_a_write_that_breaks_off_is_recorded_as_unknown_not_done(self):
        action = self.draft()
        with patch.object(google_calendar, "remove_calendar_events", side_effect=RuntimeError("mất mạng")):
            result, _ = self.say("Cho phép một lần", control="confirm", draft_id=action["draft_id"], draft_hash=action["draft_hash"])
        self.assertEqual(result.task_status, "interrupted")
        self.assertEqual(self.closed(result)["status"], "unknown")

    def test_cancelled_expired_and_replaced_drafts_are_recorded_and_a_waiting_one_is_not(self):
        action = self.draft()
        kept, _ = self.say("Xác nhận", control="confirm", draft_id=action["draft_id"], draft_hash="0" * 64)
        self.assertIsNone(self.closed(kept))  # refused: the draft still waits
        cancelled, _ = self.say("Hủy", control="cancel", draft_id=action["draft_id"])
        self.assertEqual(self.closed(cancelled), {"draft_id": action["draft_id"], "status": "cancelled", "at": NOW.isoformat()})

        old = self.draft()
        replaced, _ = self.say("Xóa lịch báo cáo", {"action": "calendar_delete", "query": "báo cáo"})
        self.assertEqual(self.closed(replaced), {"draft_id": old["draft_id"], "status": "replaced", "at": NOW.isoformat()})

        waiting = next(item for item in replaced.actions if item["type"] == "confirm_draft")
        with patch("app.core.tasks.task_agent.now_local", return_value=NOW + timedelta(minutes=16)):
            expired, _ = self.say("Hủy", control="cancel", draft_id=waiting["draft_id"])
        self.assertEqual(self.closed(expired)["status"], "expired")


def test_what_a_turn_did_to_the_open_draft():
    def outcome(task, change, action, task_status):
        state = {"pending": {"id": "d1", "expires_at": (NOW + timedelta(minutes=5)).isoformat(), **task}}
        opened = confirmations.open_draft(state, NOW)
        change(state)
        closed = confirmations.closed_draft(opened, state, action, task_status, NOW)
        return closed and (closed["status"], closed["at"])

    waiting, allowed = {"awaiting_confirmation": True}, {"confirmed": True, "confirmed_at": "2026-10-22T09:50:00+07:00"}
    now = NOW.isoformat()

    def allow(state):
        state["pending"].update(confirmed=True, confirmed_at=now)

    def finish(state):
        allow(state)
        state["pending"] = None

    def follow(state):
        allow(state)
        state["pending"] = {"id": "d2", "awaiting_confirmation": True}

    def replace(state):
        state["pending"] = {"id": "d2", "awaiting_confirmation": True}

    def drop(state):
        state["pending"] = None

    assert outcome({}, drop, "agent_run", "done") is None                        # no card was shown for it
    assert outcome(waiting, lambda state: None, "agent_run", "done") is None      # still waiting
    assert outcome(waiting, finish, "confirm", "done") == ("done", now)
    assert outcome(waiting, finish, "confirm", "needs_information") == ("unfinished", now)
    assert outcome(waiting, finish, "confirm", "interrupted") == ("unknown", now)  # the portal stopped answering
    assert outcome(waiting, allow, "confirm", "authentication_required") == ("unfinished", now)
    assert outcome(waiting, follow, "confirm", "awaiting_confirmation") == ("done", now)  # classes cancelled, then their calendar
    assert outcome(waiting, replace, "agent_run", "awaiting_confirmation") == ("replaced", now)
    assert outcome(waiting, drop, "confirm", "needs_information") == ("expired", now)
    # Allowed in an earlier turn and waiting for a sign-in: going on keeps that time; other work leaves its record.
    assert outcome(allowed, drop, "resume", "done") == ("done", allowed["confirmed_at"])
    assert outcome(allowed, replace, "agent_run", "awaiting_confirmation") is None


def test_replacing_a_saved_fact_needs_the_typed_phrase_or_the_bound_button():
    pending = {"id": "d1", "intent": {"action": "index_document"}, "graph_conflict": True}
    action = confirmations.confirm_action(dict(pending), NOW)
    assert action["confirm_label"] == "Chốt thay thế" and action["danger"]


def test_refusal_rules():
    pending = {"id": "d1", "intent": {"action": "calendar_add"}}
    action = confirmations.confirm_action(pending, NOW)
    assert confirmations.refusal(pending, "d1", action["draft_hash"], NOW) is None
    assert confirmations.refusal(pending, "d1", None, NOW) is None             # typed "chốt"
    assert confirmations.refusal(pending, "other", None, NOW)[1] is False
    pending["intent"]["action"] = "calendar_delete"                             # the draft changed after it was shown
    assert confirmations.refusal(pending, "d1", action["draft_hash"], NOW) == (confirmations.CHANGED, False)
    assert confirmations.refusal(pending, "d1", None, NOW + timedelta(minutes=15)) == (confirmations.EXPIRED, True)


def test_every_action_the_app_emits_is_typed_and_unknown_types_are_refused():
    adapter = TypeAdapter(ChatAction)
    for action in ({"type": "builtin_skill", "skill_id": "student-qa"}, {"type": "user_skill", "skill_ids": ["x"]},
                   {"type": "student_request_form", "template_id": None}, {"type": "builtin_manager", "manager": "skills"},
                   {"type": "connect_google", "label": "Đăng nhập Google"},
                   {"type": "setup_google", "url": "/connections/google", "label": "Hướng dẫn"},
                   {"type": "confirm_draft", "draft_id": "d", "expires_at": NOW.isoformat()},
                   {"type": "pending_draft", "draft_id": "d", "expires_at": None}):
        adapter.validate_python(action)
    with pytest.raises(ValidationError):
        adapter.validate_python({"type": "send_money"})
    schema = json.dumps(ChatResponseOut.model_json_schema())
    assert '"discriminator"' in schema and "confirm_draft" in schema


def test_button_fields_change_the_receipt_fingerprint_only_when_present():
    base = dict(question="Xác nhận", session_id=uuid4(), request_id=uuid4(), draft_id=uuid4())
    plain = chat_store.request_fingerprint(ChatRequest(**base))
    pressed = chat_store.request_fingerprint(ChatRequest(**base, control="confirm", draft_hash="a" * 64))
    assert plain != pressed
    assert plain == chat_store.request_fingerprint(ChatRequest(**base, control=None))
    with pytest.raises(ValidationError):
        ChatRequest(**base, draft_hash="not-a-hash")


def test_a_draft_names_the_card_buttons_not_typed_words():
    deleting = confirmations.confirm_action({"id": "d1", "intent": {"action": "calendar_delete"}}, NOW)
    text = "Sẽ xóa 2 mục.\nNhắn 'chốt' để xác nhận xóa, hoặc 'hủy' để giữ lịch."
    assert confirmations.button_wording(text, deleting) == (
        "Sẽ xóa 2 mục.\nBấm «Xác nhận xóa (một lần)» bên dưới để xác nhận xóa, hoặc «Hủy bản nháp» để giữ lịch.")
    saving = confirmations.confirm_action({"id": "d2", "intent": {"action": "calendar_add"}}, NOW)
    assert confirmations.button_wording("Bảng.\nNhắn 'chốt lịch' để lưu, hoặc gửi chỉnh sửa.", saving) == (
        "Bảng.\nBấm «Cho phép một lần» bên dưới để lưu, hoặc gửi chỉnh sửa.")
    assert confirmations.button_wording("Nhắn 'tiếp tục' để thử lại.", saving) == "Nhắn 'tiếp tục' để thử lại."
    # Mid-sentence the verb stays lower case and "cần" goes: not "Thay thế (cần Bấm «…»)".
    replacing = confirmations.confirm_action({"id": "d3", "intent": {"action": "index_document"}, "graph_conflict": [1]}, NOW)
    assert confirmations.button_wording("Thay thế (cần nhắn 'chốt thay thế'):\n• MI1110", replacing) == (
        "Thay thế (bấm «Chốt thay thế (một lần)» bên dưới):\n• MI1110")


def test_a_series_says_its_end_and_count_as_the_preview_does():
    from app.skill_runtime.personal_calendar import calendar_preview
    event = {"id": "e1", "title": "Họp", "day": "2026-10-30", "start": "10:30:00", "end": "11:00:00",
             "recurrence": ["RRULE:FREQ=WEEKLY;BYDAY=TU,FR;UNTIL=20261231T165959Z"],
             "excluded_starts": ["2026-11-06T10:30:00+07:00"]}
    change = confirmations.draft_changes({"id": "d1", "intent": {"action": "calendar_add"}, "prepared": [event]})[0]
    assert change["until"] == "2026-12-31"
    assert f": {change['count']} buổi, đến 31/12/2026." in calendar_preview.series_counts([event])


def test_the_card_says_what_is_written_and_where():
    def effect(action, **pending):
        extra = pending.pop("intent", {})
        return confirmations.effect({"id": "d", "intent": {"action": action, **extra}, **pending})
    local, copied = {"id": "a", "title": "A"}, {"id": "b", "title": "B", "google_copy": True}
    assert effect("calendar_add", prepared=[local]) == "Ghi 1 lịch vào lịch trên máy"
    assert effect("calendar_add", prepared=[local, copied]) == "Ghi 2 lịch vào lịch trên máy và Google Calendar"
    assert effect("calendar_add", intent={"calendar_provider": "google"}, prepared=[local]) == "Ghi 1 lịch vào Google Calendar"
    assert effect("calendar_update", prepared=[copied]) == "Sửa lịch này trong lịch trên máy và Google Calendar"
    assert effect("calendar_delete", delete_targets=[local]) == "Xóa 1 lịch khỏi lịch trên máy"
    assert effect("calendar_delete", delete_targets=[local], google_targets=[copied], touches_google=True) == (
        "Xóa 2 lịch khỏi lịch trên máy và Google Calendar")
    assert effect("calendar_delete", intent={"calendar_provider": "google"}, delete_targets=[REMOTE]) == "Xóa 1 lịch khỏi Google Calendar"
    assert effect("calendar_update", class_refresh=[{"before": {}, "after": copied}]) == (
        "Sửa 1 lịch nhắc của lớp trong lịch trên máy và Google Calendar")
    assert effect("class_register", selection=[1]) == "Gửi yêu cầu đăng ký lớp trên cổng QLĐT của trường"
    assert effect("course_register", intent={"registration_operation": "cancel"}) == "Gửi yêu cầu hủy học phần trên ctt-sis của trường"
    assert effect("advisory") is None  # unknown: the card says nothing rather than guess


def test_a_calendar_draft_lists_its_changes_for_the_card():
    """The confirm card lists what a calendar draft adds or deletes (web/src/cards/WeekPreview.tsx): title and times only."""
    adding = {"id": "d1", "intent": {"action": "calendar_add"}, "prepared": [
        {"id": "e1", "title": "Ôn thi", "day": "2026-12-20", "start": "09:00:00", "end": "10:30:00",
         "recurrence": ["RRULE:FREQ=WEEKLY"], "notes": "riêng tư"}]}
    action = confirmations.confirm_action(adding, NOW)
    assert action["changes"] == [{"op": "add", "title": "Ôn thi", "start": "2026-12-20T09:00:00",
                                  "end": "2026-12-20T10:30:00", "weekly": True}]
    deleting = {"id": "d2", "intent": {"action": "calendar_delete"}, "delete_targets": [REMOTE]}
    assert confirmations.draft_changes(deleting) == [{"op": "delete", "title": "Viết báo cáo",
                                                      "start": "2026-10-23T14:00:00+07:00", "end": None, "weekly": False}]
    assert confirmations.draft_changes({"id": "d3", "intent": {"action": "class_register"}}) == []
    # One time of a series goes: the card must not say «hằng tuần»; the whole series, it says when it ends.
    weekly = {**REMOTE, "recurrence": ["RRULE:FREQ=WEEKLY;BYDAY=FR;UNTIL=20261231T165959Z"]}
    once = confirmations.draft_changes({"id": "d4", "intent": {"action": "calendar_delete"}, "delete_targets": [weekly]})[0]
    assert once["weekly"] is False and "until" not in once
    series = confirmations.draft_changes({"id": "d5", "intent": {"action": "calendar_delete", "delete_series": True}, "delete_targets": [weekly]})[0]
    assert (series["weekly"], series["until"], "count" in series) == (True, "2026-12-31", False)
    assert TypeAdapter(ChatAction).validate_python(action).changes[0].weekly is True  # the published schema takes it
