"""Busy intervals in a date range from the saved calendars (and Google with scope=all), for the calendar's agent
tools (agent_tools.py: read_schedule, find_free_slots, and draft_calendar's re-check). Tests patch
``schedule_snapshot`` here, where agent_tools.py looks it up."""
from __future__ import annotations

from datetime import datetime, time, timedelta

from app.core.clock import LOCAL_TZ
from skills.connections.scripts import google_calendar
from skills.personal_calendar.scripts import telegram_calendar
from skills.study_profile.scripts import private_graph
from skills.study_profile.scripts import schedule_times


def schedule_snapshot(args):
    begin = datetime.combine(args.from_day, time.min, LOCAL_TZ)
    end = datetime.combine(args.to_day + timedelta(days=1), time.min, LOCAL_TZ)
    # Deduplicate the local calendar's mirror in the private graph.
    stored = {event['id']: event for event in [*private_graph.schedule(), *telegram_calendar.all_events()]}
    busy = []
    for event in stored.values():
        for left, right in schedule_times.readable_occurrences(event, begin, end):  # a broken row is skipped (#26)
            busy.append({'id': event['id'], 'title': event['title'], 'start': left.isoformat(), 'end': right.isoformat()})
    if args.scope == 'all':
        if not google_calendar.TOKEN_FILE.is_file():
            raise ValueError('Chưa kết nối Google; không thể kết luận giờ trống trên tất cả lịch. Hãy kết nối Google hoặc chọn chỉ lịch đã lưu trên máy.')
        remote = google_calendar.read_calendar(begin, end)
        for item in remote:
            if schedule_times.takes_no_time(item):  # all-day, "free": the conflict check ignores them too (#70)
                continue
            start, finish = item.get('start', {}), item.get('end', {})
            left = datetime.fromisoformat(start.get('dateTime', start.get('date'))).replace(tzinfo=LOCAL_TZ) if 'dateTime' not in start else datetime.fromisoformat(start['dateTime']).astimezone(LOCAL_TZ)
            right = datetime.fromisoformat(finish.get('dateTime', finish.get('date'))).replace(tzinfo=LOCAL_TZ) if 'dateTime' not in finish else datetime.fromisoformat(finish['dateTime']).astimezone(LOCAL_TZ)
            busy.append({'id': item['id'], 'title': item.get('title', ''), 'start': left.isoformat(), 'end': right.isoformat()})
    return sorted(busy, key=lambda item: item['start'])
