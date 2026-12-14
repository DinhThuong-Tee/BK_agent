"""Unit tests of app/agent/approvals.py, the PendingAction state machine.

Note: the chat runtime does not run this state machine. It only reuses ``hash_payload`` for ``draft_hash``
(app/agent/confirmations.py). The real draft → confirm path, including a confirmation with a wrong ``draft_hash``
being refused and the draft kept, is tested end to end in tests/chat/test_confirmations.py and in
``test_runtime_refuses_a_wrong_draft_hash`` below.
"""
from datetime import datetime, timedelta, timezone
from uuid import uuid4
import unittest

from app.agent.approvals import (
    begin_execution,
    create_pending_action,
    decide_action,
    finish_execution,
    hash_payload,
    submit_for_approval,
)
from app.contracts.actions import PendingActionStatus


class ApprovalGateTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 2, 10, 0, tzinfo=timezone.utc)
        self.payload = {"title": "Hẹn cố vấn", "start": "2026-11-03T09:00:00+07:00"}
        self.action = create_pending_action(
            conversation_id=uuid4(),
            request_id=uuid4(),
            skill_id="personal-calendar",
            action_type="calendar.create",
            payload=self.payload,
            preview="Tạo lịch Hẹn cố vấn lúc 09:00 ngày 03/11.",
            idempotency_key="chat-request:calendar.create:1",
            now=self.now,
        )

    def test_payload_hash_is_stable_across_key_order_and_unicode(self):
        self.assertEqual(
            hash_payload({"title": "Hẹn cố vấn", "room": "D3"}),
            hash_payload({"room": "D3", "title": "Hẹn cố vấn"}),
        )

    def test_action_requires_approval_and_exact_preview_before_execution(self):
        awaiting = submit_for_approval(self.action)
        approved = decide_action(
            awaiting, approved=True, presented_hash=awaiting.payload_hash, now=self.now + timedelta(minutes=1)
        )
        executing = begin_execution(
            approved, current_payload=dict(self.payload), now=self.now + timedelta(minutes=2)
        )
        finished = finish_execution(
            executing, outcome="succeeded", now=self.now + timedelta(minutes=3)
        )
        self.assertEqual(awaiting.status, PendingActionStatus.AWAITING_APPROVAL)
        self.assertEqual(approved.status, PendingActionStatus.APPROVED)
        self.assertEqual(executing.status, PendingActionStatus.EXECUTING)
        self.assertEqual(finished.status, PendingActionStatus.SUCCEEDED)
        self.assertEqual(finished.completed_at, self.now + timedelta(minutes=3))

    def test_rejection_is_terminal(self):
        awaiting = submit_for_approval(self.action)
        rejected = decide_action(
            awaiting, approved=False, presented_hash=awaiting.payload_hash, now=self.now + timedelta(minutes=1)
        )
        self.assertEqual(rejected.status, PendingActionStatus.REJECTED)
        with self.assertRaisesRegex(ValueError, "không còn chờ duyệt"):
            decide_action(rejected, approved=True, presented_hash=rejected.payload_hash, now=self.now)

    def test_changed_preview_or_payload_cannot_be_approved(self):
        awaiting = submit_for_approval(self.action)
        with self.assertRaisesRegex(ValueError, "đã thay đổi"):
            decide_action(awaiting, approved=True, presented_hash="0" * 64, now=self.now)
        awaiting.payload["start"] = "2026-11-03T10:00:00+07:00"
        with self.assertRaisesRegex(ValueError, "đã thay đổi"):
            decide_action(awaiting, approved=True, presented_hash=awaiting.payload_hash, now=self.now)

    def test_modified_payload_cannot_execute_after_approval(self):
        awaiting = submit_for_approval(self.action)
        approved = decide_action(
            awaiting, approved=True, presented_hash=awaiting.payload_hash, now=self.now + timedelta(minutes=1)
        )
        changed = {**self.payload, "start": "2026-11-03T10:00:00+07:00"}
        with self.assertRaisesRegex(ValueError, "không khớp"):
            begin_execution(approved, current_payload=changed, now=self.now + timedelta(minutes=2))

    def test_expired_action_cannot_be_approved_or_executed(self):
        awaiting = submit_for_approval(self.action)
        late = self.now + timedelta(minutes=11)
        with self.assertRaisesRegex(ValueError, "hết hạn"):
            decide_action(awaiting, approved=True, presented_hash=awaiting.payload_hash, now=late)

    def test_explicit_unknown_outcome_is_preserved(self):
        awaiting = submit_for_approval(self.action)
        approved = decide_action(
            awaiting, approved=True, presented_hash=awaiting.payload_hash, now=self.now + timedelta(minutes=1)
        )
        executing = begin_execution(
            approved, current_payload=self.payload, now=self.now + timedelta(minutes=2)
        )
        unknown = finish_execution(executing, outcome="unknown", now=self.now + timedelta(minutes=3))
        self.assertEqual(unknown.status, PendingActionStatus.UNKNOWN)

    def test_runtime_refuses_a_wrong_draft_hash(self):
        """The runtime path (confirmations.refusal) — not the state machine above — guards chat confirmations."""
        from app.agent import confirmations
        pending = {"id": "draft-1", "intent": {"action": "calendar_add"}, "prepared": [self.payload]}
        action = confirmations.confirm_action(pending, self.now)
        self.assertEqual(action["draft_hash"], hash_payload(confirmations.draft_payload(pending)))
        self.assertIsNone(confirmations.refusal(pending, "draft-1", action["draft_hash"], self.now))
        self.assertEqual(confirmations.refusal(pending, "draft-1", "0" * 64, self.now), (confirmations.CHANGED, False))
        pending["prepared"] = [{**self.payload, "start": "2026-11-03T10:00:00+07:00"}]
        self.assertEqual(confirmations.refusal(pending, "draft-1", action["draft_hash"], self.now),
                         (confirmations.CHANGED, False))


if __name__ == "__main__":
    unittest.main()
