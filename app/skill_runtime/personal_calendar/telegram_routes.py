"""HTTP routes /v1/telegram of the reminder bot: status and the delivery review, pairing a recipient, a test message,
disconnecting. Split out of telegram_calendar.py (store, reminders, worker) on 2026-12-08.

Everything shared is read as an attribute of telegram_calendar (``telegram_calendar.api``, ``.DB_PATH``, ``.lock``…), so a
test patches it there; only the pairing in progress (``pending``) and ``settings`` live here.
"""
from __future__ import annotations

import json
import secrets
import sqlite3
import time as clock
from contextlib import closing
from datetime import date, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.core import clock as local_clock
from app.core import local_secrets
from app.core.clock import LOCAL_TZ
from app.core.http_guard import require_local_json, require_loopback_origin
from app.core.settings import settings
from app.skill_runtime.personal_calendar import telegram_calendar

router = APIRouter(prefix="/v1/telegram", tags=["telegram"])
pending = None  # the pairing in progress: bot, code, expiry, getUpdates offset


def _review_credentials():
    """Read pairing status without migrating legacy telegram_calendar.credentials or writing files."""
    try:
        token = telegram_calendar.bot_token()
    except HTTPException:
        return False, False, None
    try:
        if telegram_calendar.RECIPIENT_FILE.is_file():
            recipient = json.loads(telegram_calendar.RECIPIENT_FILE.read_text(encoding='utf-8'))
            if recipient['bot_id'] == token.split(':', 1)[0]:
                return True, True, recipient
        elif telegram_calendar.TOKEN_FILE.is_file():
            legacy = local_secrets.load(telegram_calendar.TOKEN_FILE)
            if legacy['token'].split(':', 1)[0] == token.split(':', 1)[0]:
                return True, True, legacy
    except (KeyError, TypeError, ValueError):
        pass
    return False, True, None


@router.get('/status')
def status(request: Request, from_day: date | None = None, to_day: date | None = None):
    require_loopback_origin(request)
    if settings.telegram_delivery_visibility_enabled:
        now = local_clock.now_local()
        first = from_day or now.date() - timedelta(days=7)
        last = to_day or now.date()
        if last < first or (last - first).days >= 31:
            raise HTTPException(422, 'Khoảng ngày cần hợp lệ và không quá 31 ngày.')
        connected, configured, recipient = _review_credentials()
        items = telegram_calendar.delivery_review(first, last, now)
        result = {'connected': connected, 'configured': configured,
                  'bot': recipient.get('username', telegram_calendar.BOT_USERNAME) if recipient else telegram_calendar.BOT_USERNAME,
                  'bot_name': telegram_calendar.BOT_NAME, 'worker_running': bool(telegram_calendar.worker and telegram_calendar.worker.is_alive()),
                  'delivery_review': {'from_day': first.isoformat(), 'to_day': last.isoformat(), 'items': items},
                  'uncertain_deliveries': sum(item['status'] == 'unknown' for item in items)}
        if connected:
            result.update({'user_id': recipient['chat_id'], 'last_error': telegram_calendar.last_error})
        return result
    try:
        config = telegram_calendar.credentials()
    except HTTPException:
        try:
            telegram_calendar.bot_token()
            configured = True
        except HTTPException:
            configured = False
        return {"connected": False, 'configured': configured, 'bot': telegram_calendar.BOT_USERNAME, 'bot_name': telegram_calendar.BOT_NAME, "worker_running": bool(telegram_calendar.worker and telegram_calendar.worker.is_alive())}
    with telegram_calendar.connection() as conn:
        uncertain = conn.execute("SELECT COUNT(*) FROM deliveries WHERE status='unknown'").fetchone()[0]
    return {"connected": True, 'configured': True, "bot": config['username'], 'user_id': config['chat_id'], "worker_running": bool(telegram_calendar.worker and telegram_calendar.worker.is_alive()),
            "last_error": telegram_calendar.last_error, "uncertain_deliveries": uncertain}


class DeliveryAcknowledgement(BaseModel):
    model_config = ConfigDict(extra='forbid')
    event_id: str = Field(min_length=1, max_length=200)
    occurrence: str = Field(min_length=1, max_length=50)


@router.post('/delivery-review/acknowledgements')
def acknowledge_delivery(payload: DeliveryAcknowledgement, request: Request):
    require_local_json(request)
    if not settings.telegram_delivery_visibility_enabled:
        raise HTTPException(404, 'Danh sách nhắc cần kiểm tra chưa được bật.')
    try:
        start = datetime.fromisoformat(payload.occurrence)
        if start.utcoffset() is None or start.astimezone(LOCAL_TZ).isoformat() != payload.occurrence:
            raise ValueError('Occurrence must be local and canonical')
    except ValueError:
        raise HTTPException(422, 'Thời điểm nhắc không hợp lệ.') from None

    if not telegram_calendar.DB_PATH.is_file():
        raise HTTPException(404, 'Nhắc lịch này không còn trong danh sách cần kiểm tra.')
    with closing(sqlite3.connect(telegram_calendar.DB_PATH.resolve().as_uri() + '?mode=rw', uri=True, timeout=20)) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='delivery_acknowledgements'").fetchone()
        if exists:
            row = conn.execute('SELECT acknowledged_at FROM delivery_acknowledgements WHERE event_id=? AND occurrence=?',
                               (payload.event_id, payload.occurrence)).fetchone()
            if row:
                return {'acknowledged': True, 'event_id': payload.event_id,
                        'occurrence': payload.occurrence, 'acknowledged_at': row[0]}
        now = local_clock.now_local()
        items = telegram_calendar._delivery_review_rows(conn, start.date(), start.date(), now)
        if not any(item['event_id'] == payload.event_id and item['occurrence'] == payload.occurrence for item in items):
            raise HTTPException(404, 'Nhắc lịch này không còn trong danh sách cần kiểm tra.')
        conn.execute('''CREATE TABLE IF NOT EXISTS delivery_acknowledgements (
            event_id TEXT NOT NULL, occurrence TEXT NOT NULL, acknowledged_at TEXT NOT NULL,
            PRIMARY KEY (event_id, occurrence))''')
        timestamp = now.isoformat()
        conn.execute('INSERT OR IGNORE INTO delivery_acknowledgements VALUES (?, ?, ?)',
                     (payload.event_id, payload.occurrence, timestamp))
        row = conn.execute('SELECT acknowledged_at FROM delivery_acknowledgements WHERE event_id=? AND occurrence=?',
                           (payload.event_id, payload.occurrence)).fetchone()
    return {'acknowledged': True, 'event_id': payload.event_id,
            'occurrence': payload.occurrence, 'acknowledged_at': row[0]}


class Setup(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Pair(BaseModel):
    model_config = ConfigDict(extra='forbid')
    user_id: int | None = Field(default=None, gt=0, le=2**52)


def pairing_details(state, reused=False):
    return {'url': f"https://t.me/{state['username']}?start={state['code']}",
            'start_command': '/start ' + state['code'], 'reused': reused,
            'message': 'Mở BK copilot (@bk_copilot_bot) và bấm Start. Nếu Telegram không hiện nút Start, sao chép lệnh bên dưới và gửi trực tiếp cho bot, rồi quay lại kết nối.'}


@router.post('/setup')
def setup(payload: Setup, request: Request):
    require_local_json(request)
    global pending
    token = telegram_calendar.bot_token()
    with telegram_calendar.lock:
        if pending and pending['expires'] > clock.monotonic() and pending['token'] == token:
            return pairing_details(pending, reused=True)
        try:
            bot = telegram_calendar.api(token, 'getMe')
        except telegram_calendar.TelegramFailure as exc:
            raise HTTPException(502, str(exc)) from None
        if bot.get('username', '').casefold() != telegram_calendar.BOT_USERNAME.casefold():
            raise HTTPException(409, 'Token đang cấu hình không thuộc @bk_copilot_bot. Chủ ứng dụng cần kiểm tra lại TELEGRAM_BOT_TOKEN.')
        code = secrets.token_urlsafe(24)
        pending = {"token": token, "username": bot['username'], "code": code, "expires": clock.monotonic() + 600, "offset": 0}
        return pairing_details(pending)


@router.post('/pair')
def pair(payload: Pair, request: Request):
    require_local_json(request)
    return pair_user(payload.user_id)


def pair_user(user_id):
    global pending
    with telegram_calendar.lock:
        if not pending or pending['expires'] < clock.monotonic():
            pending = None
            raise HTTPException(410, "Phiên kết nối hết hạn. Bấm Tạo liên kết kết nối để thử lại.")
        current, offset = pending, pending['offset']
    # Telegram is asked without the telegram_calendar.lock (up to 3 × 15 s), so calendar saves, deletes and reminders never wait on it.
    updates, failure = [], None
    try:
        for _ in range(3):
            page = telegram_calendar.api(current['token'], 'getUpdates', {"offset": offset, "timeout": 0, 'limit': 100, "allowed_updates": ["message"]})
            updates.extend(page)
            if page:
                offset = max(offset, max(item['update_id'] for item in page) + 1)
            if len(page) < 100:
                break
    except telegram_calendar.TelegramFailure as exc:
        failure = str(exc)
    with telegram_calendar.lock:
        if pending is not current:
            raise HTTPException(410, "Phiên kết nối đã thay đổi trong lúc kiểm tra. Bấm Tạo liên kết kết nối để thử lại.")
        pending['offset'] = max(pending['offset'], offset)
        if failure:
            raise HTTPException(502, failure)
        start_without_code = False
        old_start = False
        for update in updates:
            pending['offset'] = max(pending['offset'], update['update_id'] + 1)
            msg = update.get('message', {})
            if msg.get('chat', {}).get('type') != 'private':
                continue
            parts = msg.get('text', '').split()
            if not parts or parts[0].casefold() not in {'/start', '/start@' + telegram_calendar.BOT_USERNAME.casefold()}:
                continue
            if len(parts) != 2 or parts[1] != pending['code']:
                if user_id and msg['chat']['id'] == user_id:
                    start_without_code |= len(parts) == 1
                    old_start |= len(parts) > 1
                continue
            pending['verified_chat_id'] = msg['chat']['id']
        if pending.get('verified_chat_id'):
            if user_id is None:
                return {'connected': False, 'user_id': pending['verified_chat_id'], 'message': 'Đã nhận được User ID từ lần bấm Start. Kiểm tra ID rồi bấm Lưu ID và kết nối.'}
            if user_id != pending['verified_chat_id']:
                raise HTTPException(409, 'ID vừa nhập không khớp tài khoản đã bấm Start. Hãy kiểm tra Telegram User ID rồi thử lại.')
            config = {"token": pending['token'], "username": pending['username'], "chat_id": user_id}
            telegram_calendar.save_credentials(config)
            pending = None
            return {"connected": True, "bot": config['username']}
        if start_without_code:
            message = 'Đã nhận /start nhưng chưa có mã kết nối. Hãy sao chép đầy đủ lệnh Start bên dưới, gửi vào @bk_copilot_bot rồi thử lại.'
        elif old_start:
            message = 'Lệnh Start đã gửi dùng mã của liên kết khác. Hãy sao chép lệnh Start hiện tại bên dưới, gửi vào @bk_copilot_bot rồi thử lại.'
        else:
            message = 'Chưa nhận được lệnh Start đúng mã. Chỉ mở liên kết chưa đủ: bấm Start trong Telegram, hoặc sao chép lệnh bên dưới gửi vào @bk_copilot_bot, rồi quay lại kết nối.'
        return {"connected": False, "message": message}


@router.post('/test')
def test_notification(request: Request):
    require_local_json(request)
    config = telegram_calendar.credentials()
    try:
        telegram_calendar.api(config['token'], 'sendMessage', {"chat_id": config['chat_id'], "text": "BK-Agent đã kết nối. Bạn sẽ nhận nhắc lịch cá nhân tại cuộc trò chuyện này."})
    except telegram_calendar.TelegramFailure as exc:
        raise HTTPException(502, str(exc)) from None
    return {"sent": True}


@router.post('/disconnect')
def disconnect(request: Request):
    require_local_json(request)
    global pending
    with telegram_calendar.lock:
        # Forget only the recipient. Fixed bot configuration stays on this machine.
        telegram_calendar.RECIPIENT_FILE.unlink(missing_ok=True)
        if telegram_calendar.TOKEN_FILE.is_file():
            try:
                legacy = local_secrets.load(telegram_calendar.TOKEN_FILE)
                legacy.pop('chat_id', None)
                local_secrets.save(telegram_calendar.TOKEN_FILE, legacy)
            except Exception:
                pass
        pending = None
    return {"connected": False}
