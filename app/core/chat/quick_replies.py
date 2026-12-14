"""Buttons for the replies an answer asks the student to type.

Skills end many answers with "nhắn “vẫn tạo”", "Nhắn 'tiếp tục' …", "nhắn “ghi đè lên Google”". Instead of making
the student type those words, every answer that names such a reply gets a ``quick_replies`` action: one button per
reply, whose press sends that very text as the next message. The server then handles it exactly as typed text, so
no skill needs a second path for a button. Templates the student must fill in ("sửa lịch số N …", "ID: 123456789")
stay text. A draft that already shows Xác nhận / Hủy (confirm_draft) gets no second button for "chốt" or "hủy".
"""
from __future__ import annotations

import re

from app.core.routing_text import fold

# nhắn 'tiếp tục' / Nhắn “vẫn tạo” / nhắn "hủy"
ASKED_REPLY = re.compile(r"[Nn]hắn\s+(?:lại\s+)?[“'\"]([^”'\"\n]{1,48})[”'\"]")
# A template, not a reply: an ellipsis, a placeholder number, an example ID.
TEMPLATE = re.compile(r"…|\.\.\.|\bN\b|\b\d{5,}\b|<|>")
CONFIRM_WORDS = {"chot", "chot lich", "huy", "xac nhan", "dong y", "ok"}
MAX_OPTIONS = 4


def options_for(answer: str, actions: list[dict]) -> list[dict]:
    """The quick replies ``answer`` asks for, in order, without duplicates."""
    has_confirm_card = any(action.get("type") == "confirm_draft" for action in actions)
    seen, options = set(), []
    for match in ASKED_REPLY.finditer(answer or ""):
        message = match[1].strip()
        key = fold(message)
        if not message or TEMPLATE.search(message) or key in seen:
            continue
        if has_confirm_card and key in CONFIRM_WORDS:
            continue  # the Xác nhận / Hủy buttons already send these
        seen.add(key)
        options.append({"label": message[:1].upper() + message[1:], "message": message})
    return options[:MAX_OPTIONS]


def attach(result) -> None:
    """Add a quick_replies action to a ChatResponse whose answer asks for typed replies (once)."""
    actions = result.actions
    if any(action.get("type") == "quick_replies" for action in actions):
        return
    options = options_for(result.answer, actions)
    if options:
        actions.append({"type": "quick_replies", "options": options})
