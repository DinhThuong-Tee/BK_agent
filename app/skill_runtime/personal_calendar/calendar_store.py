"""The personal calendar saved on this computer: events, their deletion by a checked snapshot, and reads by date.

Nothing here reminds the student: reminders come only from Google Calendar (google_mirror.py copies an event there).
The file keeps its old name, ``telegram-calendar.sqlite3``, so calendars saved by earlier versions stay.
"""
from __future__ import annotations

import json
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta

from fastapi import HTTPException

from app.core.clock import LOCAL_TZ
from app.core.settings import ROOT
from app.core.sqlite_db import open_db
from app.skill_runtime.personal_calendar import calendar_schema
from mcp_servers.core import owner_data
from mcp_servers.services.study_profile import private_graph
from mcp_servers.services.study_profile import schedule_times

DB_PATH = ROOT / "data" / "telegram-calendar.sqlite3"
LOCAL = 'local'  # calendar_provider of an event saved here
lock = threading.RLock()
schema_ready: set[str] = set()  # DB files this process already migrated (calendar_schema)


def is_local(item) -> bool:
    """Whether a listed or indexed item is an event of this store ('telegram': its name in data saved before 2026-12-19)."""
    return item.get('calendar_provider') in (LOCAL, 'telegram')


@contextmanager
def connection():
    owner_data.check("lịch cá nhân (calendar_store)")  # closed while an outside agent's MCP call runs
    path = str(DB_PATH)
    # The migrations run once per file and process (again if the file was removed).
    needs_schema = path not in schema_ready or not DB_PATH.is_file()
    with open_db(DB_PATH, timeout=20) as conn:
        if needs_schema:
            calendar_schema.migrate(conn)
        schema_ready.add(path)
        yield conn


def save_events(events, update=False):
    # Everything the graph mirror would refuse is refused before anything is saved (plan item L3).
    for event in events:
        private_graph.ensure_indexable({**event, 'calendar_provider': LOCAL})
    with lock:
        with connection() as conn:
            for event in events:
                data = json.dumps({**event, 'calendar_provider': LOCAL}, ensure_ascii=False)
                if update:
                    cursor = conn.execute('UPDATE events SET data=? WHERE id=?', (data, event['id']))
                    if not cursor.rowcount:
                        raise HTTPException(409, 'Lịch cần sửa đã bị xóa. Hãy đọc lại lịch trước khi thay đổi.')
                else:
                    conn.execute("INSERT OR IGNORE INTO events VALUES (?, ?)", (event['id'], data))
        for event in events:
            private_graph.index_event({**event, 'calendar_provider': LOCAL}, source='user-confirmed')


def mark_events(fields):
    """Add bookkeeping fields to saved events ({id: {field: value}}) without touching their times or reminders;
    returns the events as saved now. Used for google_copy and google_etag, which the graph does not index."""
    changed = []
    with lock, connection() as conn:
        for event_id, extra in fields.items():
            row = conn.execute('SELECT data FROM events WHERE id=?', (event_id,)).fetchone()
            if row and extra:
                event = {**json.loads(row[0]), **extra}
                conn.execute('UPDATE events SET data=? WHERE id=?', (json.dumps(event, ensure_ascii=False), event_id))
                changed.append(event)
    return changed


def set_google_etags(etags):
    """Record the etag of the app's last write of each mirrored event ({id: etag}); a later write compares it with
    Google's to see an edit made there (google_calendar.publish_event). Nothing else of the event changes."""
    mark_events({event_id: {'google_etag': etag} for event_id, etag in etags.items() if etag})


def remove_events(event_ids):
    """Remove whole saved events by id (e.g. a class cancelled on the portal); returns the count."""
    ids = sorted(set(event_ids))
    if not ids:
        return 0
    with lock, connection() as conn:
        return conn.execute(f"DELETE FROM events WHERE id IN ({','.join('?' for _ in ids)})", ids).rowcount


def all_events():
    with connection() as conn:
        return [json.loads(row[0]) for row in conn.execute('SELECT data FROM events')]


def read_calendar(begin, finish, query=''):
    result = []
    for event in all_events():
        if query.casefold() not in event['title'].casefold():
            continue
        for start, end in schedule_times.readable_occurrences(event, begin, finish):  # a broken row is skipped (#26)
            result.append({"id": event['id'] + '@' + start.isoformat(), "local_id": event['id'],
                           "title": event['title'], "start": {"dateTime": start.isoformat()},
                           "end": {"dateTime": end.isoformat()}, 'calendar_provider': LOCAL,
                           "reminder_minutes": event['reminder_minutes'],
                           "recurrence": event.get('recurrence', [])})
    return sorted(result, key=lambda item: item['start']['dateTime'])


def delete_events(matches, series=False):
    """Delete checked occurrences; with `series`, a recurring match removes its whole event row."""
    stale = "Lịch đã thay đổi hoặc không còn tồn tại. Hãy đọc lại danh sách lịch trước khi xóa."
    with lock:
        with connection() as conn:
            conn.execute('BEGIN IMMEDIATE')
            events, checked, seen = {}, [], set()
            # Validate the entire snapshot before changing any occurrence.
            for match in matches:
                if not is_local(match):
                    raise HTTPException(409, "Hãy đọc lại danh sách lịch cá nhân trước khi chọn số để xóa.")
                try:
                    local_id = match['local_id']
                    start = datetime.fromisoformat(match['start']['dateTime'])
                    end = datetime.fromisoformat(match['end']['dateTime'])
                    title = match['title']
                    if start.utcoffset() is None or end.utcoffset() is None:
                        raise ValueError('timezone required')
                    start = start.astimezone(LOCAL_TZ)
                    end = end.astimezone(LOCAL_TZ)
                except (KeyError, TypeError, ValueError, OverflowError):
                    raise HTTPException(409, stale) from None
                if local_id not in events:
                    row = conn.execute('SELECT data FROM events WHERE id=?', (local_id,)).fetchone()
                    if not row:
                        raise HTTPException(409, stale)
                    events[local_id] = json.loads(row[0])
                event = events[local_id]
                occurrence = (local_id, start.isoformat())
                if occurrence in seen or title != event['title'] or not any(
                    actual_start == start and actual_end == end
                    for actual_start, actual_end in schedule_times.occurrences(event, start, start + timedelta(microseconds=1))
                ):
                    raise HTTPException(409, stale)
                seen.add(occurrence)
                checked.append((local_id, start.isoformat()))

            removed = set()
            for local_id, occurrence in checked:
                event = events[local_id]
                if event.get('recurrence') and not series:
                    event['excluded_starts'] = sorted(set(event.get('excluded_starts', []) + [occurrence]))
                else:
                    conn.execute('DELETE FROM events WHERE id=?', (local_id,))
                    removed.add(local_id)
            for local_id, event in events.items():
                if local_id not in removed:
                    conn.execute('UPDATE events SET data=? WHERE id=?', (json.dumps(event, ensure_ascii=False), local_id))
        for local_id, event in events.items():
            if local_id in removed:
                private_graph.remove_event(event['id'])
            else:
                private_graph.index_event(event, source='user-confirmed')
        if series:
            return [{"title": events[local_id]['title'], "status": "deleted"} for local_id in dict.fromkeys(local_id for local_id, _ in checked)]
        return [{"title": events[local_id]['title'], "status": "deleted"} for local_id, _ in checked]
