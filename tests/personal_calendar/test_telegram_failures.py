"""Telegram refusals a retry cannot fix, and a lost pairing, are said instead of retried or silent
(skills review 2026-12-08)."""
import unittest
from unittest.mock import MagicMock, patch

from app.skill_runtime.personal_calendar import telegram_calendar as tg
from tests.personal_calendar import test_telegram_calendar as base


def refused(code):
    response = MagicMock(status_code=code)
    response.json.return_value = {"ok": False, "error_code": code, "description": "Forbidden"}
    client = MagicMock()
    client.__enter__.return_value.post.return_value = response
    return client


class TelegramFailureTests(unittest.TestCase):
    setUp = base.TelegramCalendarTests.setUp
    tearDown = base.TelegramCalendarTests.tearDown
    connect = base.TelegramCalendarTests.connect

    def test_a_blocked_bot_is_permanent_with_its_reason(self):
        for code in (400, 403):
            with self.subTest(code=code), patch.object(tg.httpx, "Client", return_value=refused(code)):
                with self.assertRaises(tg.TelegramFailure) as caught:
                    tg.api("1:x", "sendMessage", {})
                self.assertTrue(caught.exception.permanent)
                self.assertEqual(str(caught.exception), tg.PERMANENT_REFUSALS[code])
        with patch.object(tg.httpx, "Client", return_value=refused(429)), self.assertRaises(tg.TelegramFailure) as caught:
            tg.api("1:x", "sendMessage", {})
        self.assertFalse(caught.exception.permanent)

    def test_a_permanent_refusal_is_not_retried(self):
        self.connect()
        tg.save_events([self.event])
        with patch.object(tg, "api", side_effect=tg.TelegramFailure(tg.PERMANENT_REFUSALS[403], permanent=True)):
            tg.tick(self.now)
        with tg.connection() as conn:
            conn.execute("UPDATE deliveries SET retry_at=0")  # even once the wait is over
        with patch.object(tg, "api", return_value={}) as send:
            tg.tick(self.now)
        send.assert_not_called()
        self.assertIn("bị chặn", tg.last_error)

    def test_a_lost_pairing_is_said_not_silent(self):
        self.connect()
        tg.save_events([self.event])
        with patch.object(tg, "last_error", ""), \
                patch.object(tg, "credentials", side_effect=tg.HTTPException(401, "x")), \
                patch.object(tg, "api") as send:
            tg.tick(self.now)
            self.assertEqual(tg.last_error, tg.CREDENTIALS_LOST)
        send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
