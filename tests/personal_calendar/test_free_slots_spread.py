"""find_free_slots over a long range reaches its last days (skills review 2026-12-08: a 31-day range used to fill
its 24 places from the first 12 days only)."""
import unittest
from datetime import datetime

from app.core.clock import LOCAL_TZ
from app.skill_runtime.personal_calendar import agent_tools as calendar_tools
from mcp_servers.services.personal_calendar import free_time

NOW = datetime(2026, 11, 30, 7, 0, tzinfo=LOCAL_TZ)


class FreeSlotsSpreadTests(unittest.TestCase):
    def slots(self, to_day):
        args = calendar_tools.FreeSlots(from_day='2026-12-01', to_day=to_day, duration_minutes=60,
                                        window_start='08:00', window_end='17:00')
        return free_time.free_slots(args, [], NOW)

    def test_a_month_reaches_its_last_week(self):
        slots = self.slots('2026-12-31')
        days = sorted({slot['day'] for slot in slots})
        self.assertEqual(len(slots), free_time.MAX_SLOTS)
        self.assertEqual(len(days), free_time.MAX_SLOTS)  # one slot on each of 24 days spread over the month
        self.assertGreaterEqual(days[-1], '2026-12-28')
        self.assertEqual(days[0], '2026-12-01')

    def test_a_week_still_gives_each_day_its_share(self):
        slots = self.slots('2026-12-07')
        per_day = {}
        for slot in slots:
            per_day.setdefault(slot['day'], []).append(slot['start'])
        self.assertEqual(len(per_day), 7)
        self.assertTrue(all(len(starts) == free_time.MAX_SLOTS // 7 for starts in per_day.values()))
        self.assertEqual(per_day['2026-12-01'], ['08:00', '09:00', '10:00'])
        self.assertEqual(slots, sorted(slots, key=lambda slot: (slot['day'], slot['start'])))


if __name__ == '__main__':
    unittest.main()
