"""Busy intervals in a date range from the saved calendars (and Google with scope=all), for the calendar's agent
tools (agent_tools.py: read_schedule, find_free_slots, and draft_calendar's re-check). Tests patch
``schedule_snapshot`` here, where agent_tools.py looks it up.

With scope=all the Google read (a network round trip) runs in a thread while this computer's calendars are read, so
the step waits for the slower of the two, not their sum (2026-12-16). Both only read; the thread gets a copy of the
turn's context (the trace), and an error of either is raised as before, the local one first."""
from __future__ import annotations

import contextvars
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta

from app.core.clock import LOCAL_TZ
from app.skill_runtime.connections import google_calendar
from app.skill_runtime.personal_calendar import telegram_calendar
from mcp_servers.services.study_profile import private_graph
from mcp_servers.services.study_profile import schedule_times


def schedule_snapshot(args):
    begin = datetime.combine(args.from_day, time.min, LOCAL_TZ)
    end = datetime.combine(args.to_day + timedelta(days=1), time.min, LOCAL_TZ)
    remote = pool = None
    if args.scope == 'all' and google_calendar.TOKEN_FILE.is_file():
        pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='google-calendar-read')
        remote = pool.submit(contextvars.copy_context().run, google_calendar.read_calendar, begin, end)
    try:
        # Deduplicate the local calendar's mirror in the private graph.
        stored = {event['id']: event for event in [*private_graph.schedule(), *telegram_calendar.all_events()]}
        busy = []
        for event in stored.values():
            for left, right in schedule_times.readable_occurrences(event, begin, end):  # a broken row is skipped (#26)
                busy.append({'id': event['id'], 'title': event['title'], 'start': left.isoformat(), 'end': right.isoformat()})
        if args.scope == 'all':
            if remote is None:
                raise ValueError('Chưa kết nối Google; không thể kết luận giờ trống trên tất cả lịch. Hãy kết nối Google hoặc chọn chỉ lịch đã lưu trên máy.')
            for item in remote.result():
                if schedule_times.takes_no_time(item):  # all-day, "free": the conflict check ignores them too (#70)
                    continue
                start, finish = item.get('start', {}), item.get('end', {})
                left = datetime.fromisoformat(start.get('dateTime', start.get('date'))).replace(tzinfo=LOCAL_TZ) if 'dateTime' not in start else datetime.fromisoformat(start['dateTime']).astimezone(LOCAL_TZ)
                right = datetime.fromisoformat(finish.get('dateTime', finish.get('date'))).replace(tzinfo=LOCAL_TZ) if 'dateTime' not in finish else datetime.fromisoformat(finish['dateTime']).astimezone(LOCAL_TZ)
                busy.append({'id': item['id'], 'title': item.get('title', ''), 'start': left.isoformat(), 'end': right.isoformat()})
        return sorted(busy, key=lambda item: item['start'])
    finally:
        if pool is not None:
            pool.shutdown(wait=False)  # after a local error the Google read is not waited for (it only reads)
