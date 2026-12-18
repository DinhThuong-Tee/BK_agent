"""One confirmation mechanism with buttons (Phase 5 of docs/improvement_plan.md, §2.4)."""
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
from app.core.tasks import intents as task_intents
from app.core.tasks.task_agent import TaskAgent
from app.core.tasks.intent_schema import Intent
from app.schemas import ChatAction, ChatRequest, ChatResponseOut
from app.skill_runtime.connections import google_calendar
from mcp_servers.services.study_profile import private_graph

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
        model = patch.object(task_intents, "extract", return_value=Intent.model_validate(intent or {"action": "clarify"}))
        with model as extract:
            return self.agent.handle(request), extract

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
            result, extract = self.say("Xác nhận", control="confirm", draft_id=action["draft_id"],
                                       draft_hash=action["draft_hash"])
        self.assertEqual(result.task_status, "done")
        extract.assert_not_called()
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
            result, extract = self.say("Hủy", control="cancel", draft_id=action["draft_id"])
        extract.assert_not_called()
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
                   {"type": "connect_telegram"}, {"type": "connect_google", "label": "Đăng nhập Google"},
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
        "Sẽ xóa 2 mục.\nBấm «Xác nhận xóa (một lần)» bên dưới để xác nhận xóa, hoặc «Từ chối và góp ý» để giữ lịch.")
    saving = confirmations.confirm_action({"id": "d2", "intent": {"action": "calendar_add"}}, NOW)
    assert confirmations.button_wording("Bảng.\nNhắn 'chốt lịch' để lưu, hoặc gửi chỉnh sửa.", saving) == (
        "Bảng.\nBấm «Cho phép một lần» bên dưới để lưu, hoặc gửi chỉnh sửa.")
    assert confirmations.button_wording("Nhắn 'tiếp tục' để thử lại.", saving) == "Nhắn 'tiếp tục' để thử lại."
    # Mid-sentence the verb stays lower case and "cần" goes: not "Thay thế (cần Bấm «…»)".
    replacing = confirmations.confirm_action({"id": "d3", "intent": {"action": "index_document"}, "graph_conflict": [1]}, NOW)
    assert confirmations.button_wording("Thay thế (cần nhắn 'chốt thay thế'):\n• MI1110", replacing) == (
        "Thay thế (bấm «Chốt thay thế (một lần)» bên dưới):\n• MI1110")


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
    assert TypeAdapter(ChatAction).validate_python(action).changes[0].weekly is True  # the published schema takes it
