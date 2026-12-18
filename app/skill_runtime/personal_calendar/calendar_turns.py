"""Per-turn hooks of the calendar (``CalendarTaskMixin`` inherits ``CalendarTurnsMixin``; TaskAgent finds the hooks by name).

- ``before_intent``: which channel a new reminder goes to (Telegram, also Google when connected), «vẫn tạo» after an
  overlap, «chỉ buổi này» under a series edit, «nhắc qua Telegram» when Google needs signing in.
- ``turn_notices``: reminders missed while the app was off or Telegram failed, and a Telegram error still there.
- ``before_turn``: Telegram paired elsewhere while this chat waited for the user ID.

The ``*_TURN`` keys live in the chat state for one turn; task_calendar reads them. A test that sets the clock for
``turn_notices`` patches ``calendar_turns.now_local``.
"""
from __future__ import annotations

import re
from datetime import datetime

from app import chat_store
from app.core.clock import LOCAL_TZ
from app.core.oauth import clients as oauth_clients
from app.core.routing_text import fold
from app.core.tasks.helpers import now_local
from app.core.tasks.intent_schema import Intent
from app.skill_runtime.connections import google_calendar
from app.skill_runtime.personal_calendar import telegram_calendar
from app.skill_runtime.personal_calendar.google_mirror import (GOOGLE_OFF, GOOGLE_OVERWRITE_DECLINED, GOOGLE_OVERWRITE_NOW,
                                                            GoogleMirrorMixin)

# Set by before_intent for this turn only: a new reminder that names no channel also goes to Google (when connected).
ALSO_GOOGLE_TURN = "calendar_also_google_turn"
# "vẫn tạo" after an overlap: set by before_intent for this turn, kept on the draft as allow_conflicts (overlap_gate).
ALLOW_CONFLICT_TURN = "calendar_allow_conflict_turn"
CREATE_ANYWAY_WORDS = ("van tao", "tao them", "du trung", "cu tao", "van luu", "cu luu", "van them", "giu ca hai",
                       "tao luon", "chap nhan trung", "van dat", "cu dat")
# "không sao" / "không đổi" accept the overlap only as the whole answer: "không sao, đổi sang 8h" is a change (review).
CREATE_ANYWAY_ALONE = re.compile(r"(?:ok |uh |u |vang |da )?khong (?:sao|doi)(?: (?:dau|ca|nhe|nha|ma|het|gi))*")
# Set by before_intent for an edit naming one occurrence of a series; read by resolve_listed_update the same turn.
ONE_OCCURRENCE_TURN = "calendar_one_occurrence_turn"
ONE_OCCURRENCE_WORDS = ("chi buoi nay", "chi lan nay", "rieng buoi nay", "chi buoi do", "chi buoi ay", "chi sua buoi nay",
                        "chi doi buoi nay", "moi buoi nay")


class CalendarTurnsMixin:
    def before_intent(self, intent, state, question, image_text):
        """A new reminder that names no channel goes to both Telegram and Google Calendar once Google is connected.

        The intent parsers write 'telegram' as their fallback, so only the student's own words count as a choice:
        naming Telegram or Google keeps that one channel. The decision is kept on the draft (``also_google``) by
        telegram_calendar; a follow-up on a Google draft stays on Google. Edits, listings and deletes are unchanged.

        A reminder whose hour needs asking first ("7h": morning or evening?) arrives as 'clarify' with its event; the
        choice then waits in ``state[ALSO_GOOGLE_TURN]`` until the answer turns it into a draft."""
        words = fold(question or '')
        named = 'telegram' in words or 'google' in words
        pending = (state.get('pending') or {}).get('intent') or {}
        state.pop(ALLOW_CONFLICT_TURN, None)  # only the turn that says "vẫn tạo" sets it
        if self.mirror_request(intent, state, words):
            return
        answer = self.overwrite_answer(state, question)
        if answer:
            # The answer to keep_google_overwrite's question: handled by resume_idle → overwrite_google, or, for
            # "không ghi đè", the question is dropped and Google keeps its version.
            intent.action = 'resume'
            state[GOOGLE_OVERWRITE_NOW if answer == 'yes' else GOOGLE_OVERWRITE_DECLINED] = True
            return
        if pending.get('action') in {'calendar_add', 'calendar_update'} and (any(
                re.search(rf'\b{phrase}\b', words) for phrase in CREATE_ANYWAY_WORDS)
                or CREATE_ANYWAY_ALONE.fullmatch(' '.join(re.findall(r'\w+', words)))):
            # "vẫn tạo" / "tạo thêm" after "Lịch bị trùng": the same draft, overlap accepted (overlap_gate).
            state[ALLOW_CONFLICT_TURN] = True
            if intent.action != pending['action']:
                intent.action, intent.continuation, intent.clarification = pending['action'], True, None
                intent.events = Intent.model_validate(pending).events
                intent.calendar_provider = pending.get('calendar_provider')
        asked = (state.get('pending') or {}).get('listed_change')
        if asked and any(phrase in words for phrase in ONE_OCCURRENCE_WORDS) and not intent.target_index:
            # “chỉ buổi này” (button) under a series edit preview: the same change, for the listed occurrence only.
            intent.action, intent.continuation, intent.clarification = 'calendar_update', False, None
            intent.target_index, intent.target_event_id = asked['index'], None
            intent.events = Intent.model_validate({'action': 'calendar_update', 'events': asked['events']}).events
        if intent.action == 'calendar_update':
            # "sửa lịch số 3 sang 20h, chỉ buổi này": edit that occurrence only (resolve_listed_update).
            state[ONE_OCCURRENCE_TURN] = any(phrase in words for phrase in ONE_OCCURRENCE_WORDS)
        if (pending.get('action') == 'calendar_add' and pending.get('calendar_provider') == 'google' and 'telegram' in words
                and 'google' not in words and intent.action in {'calendar_add', 'clarify', 'resume', 'confirm'}):
            # "nhắc qua Telegram", offered when Google needs signing in (need_google): the same events become a new
            # Telegram draft, previewed again before saving; the Google draft is archived by the core as usual.
            intent.action, intent.continuation, intent.calendar_provider = 'calendar_add', True, 'telegram'
            intent.clarification = None
            intent.events = Intent.model_validate(pending).events
            state.pop(ALSO_GOOGLE_TURN, None)
            return
        if intent.continuation and intent.action == 'calendar_add' and pending.get('action') == 'calendar_add':
            if not named and pending.get('calendar_provider') == 'google':
                intent.calendar_provider = 'google'
            elif not named and intent.calendar_provider != 'google':
                # The core replaces the draft on a follow-up ("10r" refused as past, then sent again), dropping its
                # also_google: keep the draft's choice, or make it now as for a new reminder.
                waiting = state.get('pending') or {}
                decided = GOOGLE_OFF if waiting.get('google_off') else waiting.get('also_google')
                state[ALSO_GOOGLE_TURN] = decided if decided is not None else google_calendar.has_session()
            return
        if not (intent.action == 'calendar_add' or (intent.action == 'clarify' and intent.events)):
            return
        state.pop(ALSO_GOOGLE_TURN, None)
        # Google understood from other words ("gg", "lịch google") is a named channel too; 'telegram' may be a fallback.
        if named or intent.calendar_provider == 'google':
            return
        if google_calendar.has_session():
            state[ALSO_GOOGLE_TURN] = True
        elif oauth_clients.exists(google_calendar.CLIENT_FILE):  # set up, not signed in: see google_since_draft
            state[ALSO_GOOGLE_TURN] = GOOGLE_OFF

    def turn_notices(self, state):
        """Told once under the next answer: reminders missed while the app was off, paused or Telegram failed
        (skill_specs 7.3 E6/E8), and a Telegram error that is still there (told again only when it changes)."""
        notes = []
        now = now_local()
        missed = telegram_calendar.missed_for_chat(now)
        if missed:
            why = {'skipped': 'chưa gửi (app tắt, đang tạm dừng nhắc hoặc Telegram chưa kết nối lúc đó)',
                   'failed_exhausted': 'gửi lỗi 5 lần', 'unknown': 'chưa rõ đã tới Telegram chưa'}
            lines = [f"• {row['title']}: {datetime.fromisoformat(row['occurrence']).astimezone(LOCAL_TZ):%H:%M %d/%m} — "
                     f"{why.get(row['status'], row['status'])}" for row in missed[:10]]
            more = f"\n… và {len(missed) - 10} lần nhắc khác." if len(missed) > 10 else ''
            # Google reminds even with this computer off: offer it for reminders that are Telegram-only and still have
            # an occurrence ahead (a reminder already past has nothing left to put on Google).
            offer = ('\nĐể không lỡ khi máy tắt, nhắn “đưa tất cả lịch cũ lên Google” (Google nhắc cả khi máy tắt).'
                     if google_calendar.has_session() and any(not event.get('google_copy') and GoogleMirrorMixin.upcoming(event, now)
                                                              for event in telegram_calendar.all_events())
                     else '')
            notes.append('⚠️ Có lời nhắc Telegram bạn có thể đã lỡ:\n' + '\n'.join(lines) + more + offer)
        error = telegram_calendar.last_error
        if error and state.get('telegram_error_told') != error:
            notes.append('⚠️ Nhắc Telegram đang gặp lỗi: ' + error)
            state['telegram_error_told'] = error
        elif not error:
            state.pop('telegram_error_told', None)
        return notes


    def before_turn(self, state, session):
        """Telegram got paired elsewhere (Connections page) while this chat was waiting for the user ID."""
        if session and state.get('awaiting_telegram_id') and telegram_calendar.is_connected():
            state.pop('awaiting_telegram_id', None)
            chat_store.put_state(session, state)
