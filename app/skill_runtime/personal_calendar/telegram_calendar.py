"""Local personal calendar and a durable, single-user Telegram reminder worker."""
from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import threading
import time as clock
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta

from fastapi import HTTPException

from app.core.sqlite_db import open_db
from app.core import local_secrets
from app.core.settings import ROOT
from mcp_servers.services.study_profile import private_graph
from mcp_servers.services.study_profile import schedule_times
from mcp_servers.services.personal_calendar.models import is_class_event
from app.skill_runtime.personal_calendar import calendar_schema
from app.core.clock import LOCAL_TZ
from app.core import clock as local_clock

logger = logging.getLogger(__name__)


def __getattr__(name: str):
    # ``telegram_calendar.httpx`` is still the httpx module (tests patch its Client through it), imported when first
    # read rather than with this module (goal 18).
    if name == "httpx":
        import httpx
        return httpx
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

BOT_NAME = 'BK copilot'
BOT_USERNAME = 'bk_copilot_bot'
DB_PATH = ROOT / "data" / "telegram-calendar.sqlite3"
TOKEN_FILE = ROOT / "data" / "telegram-token.bin"
RECIPIENT_FILE = ROOT / 'data' / 'telegram-recipient.json'
lock = threading.RLock()
worker_stop = threading.Event()
# The desktop tray's "Tạm dừng nhắc lịch" (desktop/tray.py). In memory: a restart resumes the reminders.
# A reminder whose event started more than 5 minutes ago is never sent (due_occurrences), so resuming
# does not flood the chat with the ones skipped while paused.
reminders_paused = threading.Event()
worker = None
last_error = ""
# Other upkeep that rides on this worker's loop (app/main.py adds them, e.g. the wayfinding image cleanup): each is
# called on every pass, the first right at start, also while reminders are paused, and keeps its own schedule.
background_jobs: list = []


schema_ready: set[str] = set()  # DB files this process already migrated (calendar_schema)
generation = 0  # bumped by every connection of this process; with the file stamp it invalidates worker_events()
events_cache: tuple = (None, [])


@contextmanager
def connection():
    global generation
    path = str(DB_PATH)
    # The migrations run once per file and process (again if the file was removed), not on every 15 s worker tick.
    needs_schema = path not in schema_ready or not DB_PATH.is_file()
    try:
        with open_db(DB_PATH, timeout=20) as conn:
            if needs_schema:
                calendar_schema.migrate(conn)
            schema_ready.add(path)
            yield conn
    finally:
        generation += 1


def worker_events():
    """Saved events for the reminder worker, re-read only after a change.

    A change by this process bumps ``generation``; one by another process changes the file's stamp. The stamp is
    taken before the read, so a write landing during the read makes the next tick read again.
    """
    global events_cache
    with lock:
        try:
            stat = DB_PATH.stat()
            stamp = (str(DB_PATH), stat.st_mtime_ns, stat.st_size)
        except OSError:
            return all_events()
        if events_cache[0] == (*stamp, generation):
            return events_cache[1]
        events = all_events()
        events_cache = ((*stamp, generation), events)
        return events


class TelegramFailure(Exception):
    """``permanent``: refused for good (blocked, chat not found, bad token): tick does not retry it (review 2026-12-08)."""

    def __init__(self, message, ambiguous=False, retry_after=60, permanent=False):
        super().__init__(message)
        self.ambiguous = ambiguous
        self.retry_after = retry_after
        self.permanent = permanent


# Refusals a retry cannot fix, with what the student should do (Telegram error_code → message).
PERMANENT_REFUSALS = {
    400: "Telegram không tìm thấy cuộc trò chuyện với bạn (User ID sai hoặc chưa bấm Start). Ghép lại Telegram ở trang Kết nối.",
    401: "Token bot Telegram không còn hợp lệ. Chủ ứng dụng cần đặt lại TELEGRAM_BOT_TOKEN.",
    403: "Bot Telegram đã bị chặn hoặc bạn chưa bấm Start. Mở bot, bỏ chặn và bấm Start.",
    404: "Token bot Telegram không còn hợp lệ. Chủ ứng dụng cần đặt lại TELEGRAM_BOT_TOKEN.",
}
# tick could not read the paired recipient or the bot token although Telegram was paired before.
CREDENTIALS_LOST = "Không đọc được kết nối Telegram (token bot hoặc người nhận đã đổi); lịch chưa được nhắc. Ghép lại ở trang Kết nối."


def api(token, method, data=None):
    import httpx  # here, not at the top: ~0.1 s off the desktop app's start (goal 18)

    # Never log the request URL: Telegram embeds the credential in its path.
    try:
        with httpx.Client(timeout=15, follow_redirects=False, trust_env=False) as client:
            response = client.post(f"https://api.telegram.org/bot{token}/{method}", json=data or {})
        if response.status_code >= 500:
            raise TelegramFailure("Telegram tạm thời không phản hồi rõ kết quả.", ambiguous=True)
        payload = response.json()
    except (httpx.ConnectError, httpx.ConnectTimeout):
        # A connection could not be established, so the message was not sent.
        raise TelegramFailure("Chưa kết nối được Telegram. Kiểm tra mạng rồi thử lại.") from None
    except (httpx.HTTPError, ValueError):
        raise TelegramFailure("Chưa kết nối được Telegram. Kiểm tra mạng rồi thử lại.", ambiguous=True) from None
    if not payload.get("ok"):
        code = payload.get("error_code", response.status_code)
        message = "Telegram từ chối yêu cầu. Kiểm tra token, bấm Start và bỏ chặn bot."
        if code == 409:
            message = "Bot đang có webhook hoặc được ứng dụng khác sử dụng. Hãy dùng một bot riêng cho BK-Agent."
        if code in PERMANENT_REFUSALS:
            raise TelegramFailure(PERMANENT_REFUSALS[code], permanent=True)
        raise TelegramFailure(message, retry_after=max(30, payload.get("parameters", {}).get("retry_after", 60)))
    return payload["result"]


def bot_token():
    token = os.getenv('TELEGRAM_BOT_TOKEN', '').strip()
    if not token and TOKEN_FILE.is_file():
        try:
            token = (local_secrets.load(TOKEN_FILE) or {})['token']
        except Exception:
            pass
    if not re.fullmatch(r'[0-9]{5,20}:[A-Za-z0-9_-]{20,100}', token):
        raise HTTPException(503, 'Chủ ứng dụng cần đặt TELEGRAM_BOT_TOKEN trong tệp .env rồi khởi động lại app. Người dùng không cần nhập token.')
    return token


def is_connected():
    try:
        credentials()
        return True
    except HTTPException:
        return False


def credentials():
    try:
        token = bot_token()
        if RECIPIENT_FILE.is_file():
            recipient = json.loads(RECIPIENT_FILE.read_text(encoding='utf-8'))
            if recipient['bot_id'] != token.split(':', 1)[0]:
                raise ValueError('Bot changed')
            return {**recipient, 'token': token}
        if TOKEN_FILE.is_file():
            legacy = local_secrets.load(TOKEN_FILE)
            if legacy['token'].split(':', 1)[0] == token.split(':', 1)[0]:
                save_credentials({**legacy, 'token': token})
                return {**legacy, 'token': token}
    except Exception:
        pass
    raise HTTPException(401, 'Chưa kết nối người nhận Telegram. Mở bot, bấm Start và nhập Telegram User ID.')


def save_credentials(value):
    RECIPIENT_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = RECIPIENT_FILE.with_suffix('.tmp')
    try:
        recipient = {'username': value['username'], 'chat_id': value['chat_id'], 'user_id': value['chat_id'],
                     'bot_id': value['token'].split(':', 1)[0]}
        temporary.write_text(json.dumps(recipient), encoding='utf-8')
        os.chmod(temporary, 0o600)
        os.replace(temporary, RECIPIENT_FILE)
    finally:
        temporary.unlink(missing_ok=True)


def _delivery_review_rows(conn, from_day: date, to_day: date, now: datetime):
    begin = datetime.combine(from_day, time.min, LOCAL_TZ)
    finish = datetime.combine(to_day + timedelta(days=1), time.min, LOCAL_TZ)
    events = [json.loads(row[0]) for row in conn.execute('SELECT data FROM events')]
    deliveries = conn.execute('SELECT event_id, occurrence, status, attempts FROM deliveries').fetchall()
    acknowledged = set()
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='delivery_acknowledgements'").fetchone():
        acknowledged = set(conn.execute('SELECT event_id, occurrence FROM delivery_acknowledgements'))
    rows = {}
    recorded = set()
    titles = {event['id']: event['title'] for event in events}
    for event_id, occurrence, state, attempts in deliveries:
        start = datetime.fromisoformat(occurrence).astimezone(LOCAL_TZ)
        if not begin <= start < finish:
            continue
        recorded.add((event_id, occurrence))
        if state == 'unknown' or state == 'failed' and attempts >= 5:
            rows[(event_id, occurrence)] = {
                'event_id': event_id, 'occurrence': occurrence,
                'title': titles.get(event_id),
                'status': 'unknown' if state == 'unknown' else 'failed_exhausted',
                'attempts': attempts,
            }
    for event in events:
        for start, _ in schedule_times.occurrences(event, begin, finish):
            if not begin <= start < finish:
                continue
            occurrence = start.isoformat()
            key = (event['id'], occurrence)
            due = start - timedelta(minutes=event['reminder_minutes'])
            if key not in recorded and due <= now and start < now - timedelta(minutes=5):
                rows[key] = {'event_id': event['id'], 'occurrence': occurrence,
                             'title': event['title'], 'status': 'skipped', 'attempts': 0}
    return sorted((item for key, item in rows.items() if key not in acknowledged),
                  key=lambda item: (item['occurrence'], item['event_id']))


MISSED_LOOKBACK_DAYS = 7


def missed_for_chat(now: datetime):
    """Reminders of the last week that were skipped (app off or paused at their time), failed 5 times or may not have
    arrived, and that the chat has not told yet; they are marked told. Unlike the review list on the page this is
    not behind TELEGRAM_DELIVERY_VISIBILITY_ENABLED: a missed reminder is always told once."""
    if not DB_PATH.is_file():
        return []
    with lock, connection() as conn:
        rows = _delivery_review_rows(conn, (now - timedelta(days=MISSED_LOOKBACK_DAYS)).date(), now.date(), now)
        told = set(conn.execute('SELECT event_id, occurrence FROM chat_notices'))
        fresh = [row for row in rows if row['title'] and (row['event_id'], row['occurrence']) not in told]
        conn.executemany('INSERT OR IGNORE INTO chat_notices VALUES (?, ?)',
                         [(row['event_id'], row['occurrence']) for row in fresh])
    return fresh


def delivery_review(from_day: date, to_day: date, now: datetime):
    """List uncertain or missed occurrences using read-only SQLite access."""
    if not DB_PATH.is_file():
        return []
    with sqlite3.connect(DB_PATH.resolve().as_uri() + '?mode=ro', uri=True) as conn:
        return _delivery_review_rows(conn, from_day, to_day, now)


def save_events(events, update=False):
    # Everything the graph mirror would refuse is refused before anything is saved (plan item L3).
    for event in events:
        private_graph.ensure_indexable({**event, "calendar_provider": "telegram"})
    with lock:
        with connection() as conn:
            for event in events:
                data = json.dumps({**event, 'calendar_provider': 'telegram'}, ensure_ascii=False)
                if update:
                    cursor = conn.execute('UPDATE events SET data=? WHERE id=?', (data, event['id']))
                    if not cursor.rowcount:
                        raise HTTPException(409, 'Lịch cần sửa đã bị xóa. Hãy đọc lại lịch trước khi thay đổi.')
                else:
                    conn.execute("INSERT OR IGNORE INTO events VALUES (?, ?)", (event['id'], data))
        for event in events:
            private_graph.index_event({**event, "calendar_provider": "telegram"}, source='user-confirmed')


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
                           "end": {"dateTime": end.isoformat()}, "calendar_provider": "telegram",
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
                if match.get('calendar_provider') != 'telegram':
                    raise HTTPException(409, "Hãy đọc lại danh sách lịch Telegram trước khi chọn số để xóa.")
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


# A HUST room code ends in its room number: D9-105, TC-208, D3-5-301 (floor = room number // 100; floor 1 is the ground
# floor, as mcp_servers/services/wayfinding/places.floor_of counts it; that skill cannot be imported here).
ROOM_NUMBER = re.compile(r"(?<![\w])[A-Za-z]{1,3}\d{0,2}(?:-\d{1,2})?[-\s.]+(\d{3,4})[A-Za-z]?(?![\w])")


def _floor(room):
    found = ROOM_NUMBER.search(room or "")
    floor = int(found[1]) // 100 if found else 0
    return floor or None


def reminder_text(event, start):
    """The Telegram message of one reminder: title, start (and for a class the school week of that day,
    config/school_calendar.yaml), the place with its floor when the room code gives one, then the notes."""
    from app.core import school_calendar
    text = f"⏰ {event['title']}\nBắt đầu: {start:%H:%M · %d/%m/%Y} (giờ Việt Nam)"
    if is_class_event(event):
        year = school_calendar.year_of(start.date())
        week = year.week_of(start.date()) if year else None
        if week:
            text += f", tuần {week} năm học {year.name}"
    if event.get('room'):
        floor = _floor(event['room'])
        text += '\nĐịa điểm: ' + event['room'] + (f" (tầng {floor})" if floor else "")
    if event.get('notes'):
        text += '\n' + event['notes']
    return text


BROKEN_EVENTS = 'Bỏ qua lịch có ngày/giờ không hợp lệ: '


def due_occurrences(events, now):
    """Occurrences whose reminder is due now; events with unreadable times are reported, not fatal."""
    due, broken = [], []
    for event in events:
        try:
            for start, _ in schedule_times.occurrences(event, now - timedelta(days=1), now + timedelta(days=2)):
                if start - timedelta(minutes=event['reminder_minutes']) <= now and start >= now - timedelta(minutes=5):
                    due.append((event, start))
        except (schedule_times.ScheduleDataMissing, KeyError, TypeError, ValueError, OverflowError):
            broken.append(str(event.get('title') or event.get('id') or '?'))
    return due, broken


def tick(now=None):
    """Claim each reminder durably before sending; ambiguous sends are never auto-repeated."""
    global last_error
    now = now or local_clock.now_local()
    try:
        config = credentials()
    except HTTPException:
        if RECIPIENT_FILE.is_file() or TOKEN_FILE.is_file():
            last_error = CREDENTIALS_LOST  # paired before: say it, instead of reminders stopping silently
        return
    if last_error == CREDENTIALS_LOST:
        last_error = ''
    due, broken = due_occurrences(worker_events(), now)
    for event, start in due:
        occurrence = start.isoformat()
        # The claim is the only step under the lock; the network call runs without it so chat
        # saves and deletes never wait on Telegram.
        with lock, connection() as conn:
            conn.execute('BEGIN IMMEDIATE')
            found = conn.execute('SELECT status, attempts, retry_at FROM deliveries WHERE event_id=? AND occurrence=?', (event['id'], occurrence)).fetchone()
            if found and (found[0] != 'failed' or found[1] >= 5 or found[2] > clock.time()):
                continue
            attempts = found[1] + 1 if found else 1
            conn.execute('INSERT OR REPLACE INTO deliveries VALUES (?, ?, ?, ?, ?)', (event['id'], occurrence, 'sending', attempts, 0))
        text = reminder_text(event, start)
        try:
            api(config['token'], 'sendMessage', {"chat_id": config['chat_id'], "text": text[:4000]})
            state, retry = 'sent', 0
            last_error = ''
        except TelegramFailure as exc:
            state = 'unknown' if exc.ambiguous else 'failed'
            retry = clock.time() + exc.retry_after
            if exc.permanent:
                attempts = 5  # the claim check skips a failed delivery after five attempts
            last_error = str(exc) + (' Chưa rõ tin đã đến hay chưa; không tự gửi lặp.' if exc.ambiguous else '')
        with lock, connection() as conn:
            conn.execute('UPDATE deliveries SET status=?, retry_at=?, attempts=? WHERE event_id=? AND occurrence=?',
                         (state, retry, attempts, event['id'], occurrence))
    if broken:
        last_error = BROKEN_EVENTS + ', '.join(broken[:5]) + '. Hãy xóa hoặc tạo lại các lịch này; các lịch khác vẫn được nhắc.'
    elif last_error.startswith(BROKEN_EVENTS):
        last_error = ''


def step():
    """One pass of the reminder loop; nothing is sent while the student has paused the reminders."""
    if not reminders_paused.is_set():
        tick()


def pause_reminders(paused: bool) -> None:
    (reminders_paused.set if paused else reminders_paused.clear)()
    logger.info("Telegram reminders %s", "paused" if paused else "resumed")


def add_background_job(job) -> None:
    """Run ``job()`` on every pass of the worker loop; an error is logged and never stops the reminders."""
    if job not in background_jobs:
        background_jobs.append(job)


def run_background_jobs() -> None:
    for job in list(background_jobs):
        try:
            job()
        except Exception:
            logger.exception('Background job %s failed', getattr(job, '__qualname__', job))


def start_worker():
    global worker
    if worker and worker.is_alive(): return
    with connection() as conn:
        conn.execute("UPDATE deliveries SET status='unknown' WHERE status='sending'")
    worker_stop.clear()
    def run():
        global last_error
        while not worker_stop.is_set():
            try: step()
            except Exception:  # the loop keeps going; the traceback goes to the log (review F084)
                logger.exception('Telegram reminder tick failed')
                last_error = 'Bộ nhắc lịch gặp lỗi; kiểm tra kết nối Telegram và khởi động lại app.'
            run_background_jobs()
            worker_stop.wait(15)
    worker = threading.Thread(target=run, name='telegram-reminders', daemon=True)
    worker.start()


def stop_worker():
    worker_stop.set()
    if worker: worker.join(timeout=20)
