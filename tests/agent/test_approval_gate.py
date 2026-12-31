"""``hash_payload`` (app/agent/approvals.py) and the refusal of a chat confirmation with another draft's hash.

The real draft → confirm path, including a wrong ``draft_hash`` being refused and the draft kept, is tested end to end
in tests/chat/test_confirmations.py.
"""
from datetime import datetime, timezone
import unittest

from app.agent.approvals import hash_payload


class ApprovalGateTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 2, 10, 0, tzinfo=timezone.utc)
        self.payload = {"title": "Hẹn cố vấn", "start": "2026-11-03T09:00:00+07:00"}

    def test_payload_hash_is_stable_across_key_order_and_unicode(self):
        self.assertEqual(
            hash_payload({"title": "Hẹn cố vấn", "room": "D3"}),
            hash_payload({"room": "D3", "title": "Hẹn cố vấn"}),
        )

    def test_runtime_refuses_a_wrong_draft_hash(self):
        """The runtime path (confirmations.refusal) guards chat confirmations."""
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
