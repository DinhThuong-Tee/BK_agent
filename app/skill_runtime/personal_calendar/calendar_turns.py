"""Per-turn hook of the calendar (``CalendarTaskMixin`` inherits ``CalendarTurnsMixin``; TaskAgent finds the hook by name).

``before_intent``: «vẫn tạo» after an overlap, «chỉ buổi này» under a series edit, the answer to "ghi đè lên Google", and
a request to put saved events on Google. The ``*_TURN`` keys live in the chat state for one turn; task_calendar reads them.
"""
from __future__ import annotations

import re

from app.core.routing_text import fold
from app.core.tasks.intent_schema import Intent
from app.skill_runtime.personal_calendar.google_mirror import GOOGLE_OVERWRITE_DECLINED, GOOGLE_OVERWRITE_NOW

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
        """Read the calendar replies the intent model may miss from the student's own words (module docstring)."""
        words = fold(question or '')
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
        if (intent.continuation and intent.action == 'calendar_add' and pending.get('action') == 'calendar_add'
                and pending.get('calendar_provider') == 'google'):
            intent.calendar_provider = 'google'  # a follow-up on a Google draft stays on Google
