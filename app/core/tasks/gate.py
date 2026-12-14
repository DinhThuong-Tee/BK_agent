"""Skip the intent model for a plain question asked in a quiet chat (plan item 2.3).

Inside a chat session every message used to go to the intent model first, so a regulations question paid for
one model call (and its latency) only to learn it was "advisory". The gate answers that without the model when
nothing in the chat could make the message a task:

- no draft waiting, no held or uncertain task, no agent work, no class list to pick from, no Telegram ID
  awaited, and no attachment (in this message or remembered by the chat);
- the message reads as a question, ``task_intents.is_task`` says no, and it is not a follow-up ("còn trường
  hợp đó?"), which the intent model rewrites into a standalone question.

Measured on evals/routing/*.jsonl (tests/routing/test_task_gate.py): no task is skipped; about three quarters of the
advisory messages that reach the TaskAgent no longer call the intent model *here*. While a user skill is enabled,
the user-skill selector (custom_skills.skill_router.select_skills) still makes its own intent-model call for each
advisory question, so those messages are not model-free yet (review F036).
"""
from __future__ import annotations

import re
import unicodedata

from app.core.chat import follow_up
from app.core.tasks import intents as task_intents
from app.core.routing_text import fold, looks_like_question, rule_text

# Session state that means work is in progress: the next message may answer it, so the model must read it.
# ``agent_run`` and ``task_archive`` are checked below instead: a finished agent run and held drafts stay in the
# state for the whole chat, which turned the gate off for good after the first one (review F109).
BUSY_STATE = ("pending", "uncertain_task", "awaiting_telegram_id", "calendar_saved_waiting_telegram", "attachment_id")
# Agent runs the next message may continue ("tiếp tục" or the missing detail); completed and cancelled are done.
OPEN_AGENT_RUN = ("running", "interrupted", "paused_limit", "needs_information", "drafted", "awaiting_call")
# A message naming held work ("Các công việc đang giữ là gì?") or an item of a list just read ("Mục số 2 là lúc
# mấy giờ?", review F040) needs the model, which sees the held tasks and the listed events.
_HELD_WORK = r"\b(?:cong viec|tac vu|ban nhap)\b"
# Asking for the held work itself ("Các việc đang giữ là gì?") needs tasks_list even with nothing held: the model
# answers "chưa có" from the empty task list instead of student-qa answering from the regulations.
_HELD_WORK_LIST = r"\b(?:viec|cong viec|tac vu|ban nhap)\s+(?:(?:dang|tam)\s+(?:giu|cho)|giu)\b"
_LISTED_ITEM = (r"\b(?:muc|so|thu)\s*(?:so\s*)?\d+\b"
                r"|\b(?:lich|su kien|buoi|muc) (?:do|nay|kia|tren|vua roi|vua doc|dau tien|cuoi cung|cuoi)\b")


# A request worded as a question ("Bạn có thể tạo lịch … không?", "Mình muốn đăng ký lớp … được không?",
# "Tối nay mình rảnh lúc nào?"): is_task calls it a question, so the gate must look for the action itself.
# The words are matched with their diacritics: folded, "đổi" is also "đối" ("đối với"), "hủy" is "huy", "bạn" is
# "bản"/"bàn", which sent regulation questions ("quy định đối với sinh viên…") to the intent model. Folded forms
# are used only for a message typed without diacritics.
_TASK_VERB = (r"\b(?:thêm|tạo|xóa|xoá|nhắc|báo|đặt lịch|đăng ký|đăng kí|hủy|huỷ|đổi|chuyển|cập nhật|ghi|rút|"
              r"lưu (?:lại|vào|điểm|tín chỉ))\b")
_ASKED_OF_APP = r"\b(?:bạn|có thể|giúp|nhờ|làm ơn|được không|được ko|nhé)\b"
_SPEAKER = r"\b(?:tôi|mình|em|tui|tớ)\b"
_OWN_TIME = r"\b(?:rảnh|có hẹn|bận gì|lịch của)\b"


def asks_for_action(text: str) -> bool:
    unaccented = fold(text) == text.lower()
    value = rule_text(text) if unaccented else " ".join(unicodedata.normalize("NFC", text.lower()).split())
    verb, asked, speaker, own_time = ((fold(pattern) for pattern in (_TASK_VERB, _ASKED_OF_APP, _SPEAKER, _OWN_TIME))
                                      if unaccented else (_TASK_VERB, _ASKED_OF_APP, _SPEAKER, _OWN_TIME))
    if re.search(verb, value) and (re.search(asked, value) or re.search(speaker, value)):
        return True
    return bool(re.search(speaker, value) and re.search(own_time, value))


def plain_question(text: str) -> bool:
    """A standalone knowledge question: what the intent model would call advisory with no rewrite."""
    return (looks_like_question(text) and not task_intents.is_task(text) and not asks_for_action(text)
            and not follow_up.is_follow_up(text))


def answers_without_model(request, state: dict) -> bool:
    if request.control or request.draft_id or request.attachment_id:
        return False
    if any(state.get(key) for key in BUSY_STATE):
        return False
    if (state.get("agent_run") or {}).get("status") in OPEN_AGENT_RUN:
        return False
    value = rule_text(request.question)
    if re.search(_HELD_WORK_LIST, value):
        return False
    if state.get("task_archive") and re.search(_HELD_WORK, value):
        return False
    if state.get("listed") and re.search(_LISTED_ITEM, value):
        return False
    return plain_question(request.question)
