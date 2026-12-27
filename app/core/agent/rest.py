"""«Làm nốt phần còn lại»: a run that ended at a card goes on with the rest of its goal (main path).

A drafting tool ends the run at its card, so of "soạn email xin nghỉ, rồi đặt lịch nộp giấy khám" only the email is
made. The next message, "làm nốt phần còn lại", used to start a new run whose goal was those words alone: the model
drafted the same email again, now with no recipient, since the address stood in the first message (don05 of
evals/agent/multi_step.jsonl, 2026-12-22). Here that message continues the ended run: its goal is the first message,
its trace says what it drafted, and a form or email card opened before is refused once (``refuse_repeat``). A calendar
or class draft may come again: removing an event and then adding one is the same tool twice.
"""
from __future__ import annotations

import json
import re

from app.core.agent import read_cache
from app.core.agent import tools as agent_tools
from app.core.routing_text import looks_like_question, rule_text

# "chuyển buổi thứ ba sang 20h" about a waiting draft: a change of it, not a request to see it again.
_CHANGE = re.compile(r'\b(?:doi|chuyen|doi lai|sua|dich|lui|day|them|bot|bo|keo dai|rut ngan)\b')
_NO_CHANGE = re.compile(r'\b(?:huy|thoi|xem lai|khong (?:doi|sua|can))\b')
MAX_WORDS = 14  # longer than this the message says what to do itself: a goal of its own
_REST = re.compile(r'\b(?:lam|xu ly|hoan thanh|hoan tat|tiep tuc|giai quyet)\b(?:\s+\w+){0,3}?\s+'
                   r'(?:phan|viec|nhung viec|cac viec|cai|y)\s+(?:con lai|kia|chua lam|chua xong)\b'
                   r'|\blam not(?:\s+(?:di|nhe|nha|luon|giup|cho)\b|\s*[.!]*$)')
REPEATED = ('Thẻ của tool này đã mở ở lượt trước và vẫn còn trong cuộc trò chuyện. Làm phần chưa làm của goal; chỉ gọi '
            'lại tool này khi goal cần thêm một thẻ khác. Không còn phần nào thì finish.')


def refuse_unchanged(state: dict, followup) -> str:
    """The words for the model when it shows the waiting draft again although the student asked to change it: the card
    came back with the old time (2026-12-24). '' when showing it is right."""
    value = rule_text(str(followup or ''))
    intent = (state.get('pending') or {}).get('intent') or {}
    if not _CHANGE.search(value) or _NO_CHANGE.search(value):
        return ''
    if intent.get('action') != 'calendar_add' or not intent.get('events'):
        return ''  # a class or course draft: its own skill reads the change
    keys = ('title', 'day', 'start', 'end', 'room', 'notes', 'reminder_minutes', 'weekdays', 'repeat_until')
    events = [{key: event[key] for key in keys if event.get(key) not in (None, '', [])} for event in intent['events']]
    return ('Sinh viên muốn ĐỔI bản nháp đang chờ, không phải xem lại. Gọi mcp__calendar__draft_calendar_change, operation=add, '
            'events = đủ mọi buổi dưới đây sau khi áp dụng thay đổi trong followup (đổi start thì đổi cả end để giữ thời lượng); bản mới '
            'thay bản cũ. Buổi đang có: ' + json.dumps(events, ensure_ascii=False))


def _drafted(run: dict) -> list[dict]:
    return [item for item in run.get('trace') or [] if item.get('result') is not None
            and agent_tools.drafts(item.get('tool') or '')]


def asked_for(text: str, run: dict) -> bool:
    """Whether ``text`` only asks for the rest of ``run``, which ended at a card (a cancelled run has no rest)."""
    ended = run.get('status') in {'completed', 'drafted'} or (run.get('status') == 'needs_information' and run.get('asks'))
    if not ended or not _drafted(run):
        return False
    value = rule_text(text or '')
    return len(value.split()) <= MAX_WORDS and bool(_REST.search(value)) and not looks_like_question(text)


def resume(state: dict, run: dict, now) -> None:
    """Open the ended run again: its reads move to the earlier questions' (they were answered, and the calendar may
    have changed since), its trace keeps the cards it opened."""
    read_cache.keep(state, run, now)
    run['trace'] = _drafted(run)
    run['opened'] = run.pop('cards', [])
    run.pop('pending_id', None)


def card_opened(run: dict, tool: str) -> None:
    """Note a card the skill shows itself (a form, an email), for a later «làm nốt phần còn lại»."""
    run['cards'] = [*(name for name in run.get('cards') or [] if name != tool), tool]


def refuse_repeat(run: dict, tool: str) -> str:
    """The words for the model when it opens again what the run opened before the student asked for the rest; once
    for each tool, since a goal may hold two emails. '' when the tool may run."""
    if tool not in (run.get('opened') or []):
        return ''
    run['opened'] = [name for name in run['opened'] if name != tool]
    return REPEATED
