"""Draft → confirm for every TaskAgent side effect: calendar saves and deletes, class registration, profile writes.

One place builds the ``confirm_draft`` action the UI renders as Xác nhận/Hủy buttons and checks a confirmation
against the draft the student saw. ``draft_hash`` (app/agent/approvals.hash_payload) covers what the preview was
made from: the understood request and the snapshot taken before any external write (prepared events, delete
targets, class or course selection, the ctt-sis course table the student saw). A confirmation that carries a hash must match it; typed "chốt" without one is still
accepted, bound to the draft ID as before. Sending email keeps its own plan + nonce (student_requests/mail_send.py).
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

from app.agent.approvals import hash_payload

DRAFT_TTL = timedelta(minutes=15)
SNAPSHOT_KEYS = ("prepared", "delete_targets", "selection", "cancelled_class_events", "graph_conflict", "class_refresh",
                 "course_table")
CHANGED = "Bản nháp cần xác nhận đã thay đổi hoặc chưa được chọn. Hãy xem lại bản nháp trước khi chốt."
EXPIRED = "Bản nháp đã hết hạn hoặc không còn hợp lệ. Hãy lập lại bản nháp."


def draft_payload(pending: dict) -> dict:
    return {"intent": pending.get("intent"), **{key: pending[key] for key in SNAPSHOT_KEYS if key in pending}}


def draft_hash(pending: dict) -> str:
    return hash_payload(draft_payload(pending))


CALENDAR_OPS = {"calendar_add": "add", "calendar_update": "update", "calendar_delete": "delete"}
MAX_CHANGES = 20


def _when(value, day=None) -> str | None:
    """An event time as local ISO text. A reminder on this computer keeps ``day`` and a time ("09:00:00"), a Google
    event ``{"dateTime"|"date": …}``, and an older record a whole ISO string."""
    if isinstance(value, dict):
        value = value.get("dateTime") or value.get("date")
    if not isinstance(value, str) or not value:
        return None
    if "T" not in value and len(value) <= 8 and isinstance(day, str) and day:
        value = f"{day[:10]}T{value}"
    return value[:40]


def draft_changes(pending: dict) -> list[dict]:
    """The calendar events a draft adds, changes or deletes, for the confirm card's list and week view: only title
    and times, read from the snapshot the hash covers (``prepared`` / ``delete_targets``). Other drafts: []."""
    intent = pending.get("intent") or {}
    op = CALENDAR_OPS.get(intent.get("action"))
    if op is None:
        return []
    events = pending.get("delete_targets") if op == "delete" else pending.get("prepared")
    changes = []
    for event in events or []:
        if not isinstance(event, dict) or not str(event.get("title") or "").strip():
            continue
        changes.append({"op": op, "title": str(event["title"])[:200],
                        "start": _when(event.get("start"), event.get("day")),
                        "end": _when(event.get("end"), event.get("end_day") or event.get("day")),
                        "weekly": bool(event.get("recurrence") or event.get("weekdays"))})
    return changes[:MAX_CHANGES]


def confirm_action(pending: dict, now: datetime) -> dict:
    """Start (or restart) the confirmation window and describe the buttons for this draft."""
    pending["expires_at"] = (now + DRAFT_TTL).isoformat()
    conflict = bool(pending.get("graph_conflict"))
    intent = pending.get("intent") or {}
    deleting = intent.get("action") == "calendar_delete"
    dropping = (intent.get("action") in {"class_register", "course_register"}
                and intent.get("registration_operation") == "cancel")
    dropped = "Xác nhận hủy học phần" if intent.get("action") == "course_register" else "Xác nhận hủy lớp"
    label = "Chốt thay thế" if conflict else ("Xác nhận xóa" if deleting else (dropped if dropping else "Xác nhận"))
    return {"type": "confirm_draft", "draft_id": pending["id"], "expires_at": pending["expires_at"],
            "draft_hash": draft_hash(pending), "confirm_label": label, "danger": conflict or deleting or dropping,
            "changes": draft_changes(pending)}


def allow_label(confirm_label: str) -> str:
    """The card's confirm button, as web/src/cards/ConfirmCard.tsx ``allowLabel`` writes it."""
    return "Cho phép một lần" if confirm_label == "Xác nhận" else f"{confirm_label} (một lần)"


# Skills end a draft with what to type ("Nhắn 'chốt' để xác nhận xóa, hoặc 'hủy' để giữ lịch."). In the chat the
# draft shows buttons instead, so that sentence names the buttons; the card still says "chốt"/"hủy" can be typed.
# Mid-sentence too ("Thay thế (cần nhắn 'chốt thay thế'):"): the verb keeps its case and a "cần" before it goes,
# so it reads "Thay thế (bấm «Chốt thay thế (một lần)» bên dưới):", not "cần Bấm".
TYPED_CONFIRM = re.compile(r"(?:cần\s+)?([Nn])hắn\s+[‘'“\"«]chốt[^’'”\"»\n]{0,20}[’'”\"»]")
TYPED_CANCEL = re.compile(r"(hoặc\s+)(?:nhắn\s+)?[‘'“\"«]hủy[’'”\"»]")


def button_wording(answer: str, action: dict) -> str:
    """``answer`` with the typed 'chốt' / 'hủy' replaced by the confirm card's own buttons."""
    if not TYPED_CONFIRM.search(answer):
        return answer
    button = f"«{allow_label(action.get('confirm_label') or 'Xác nhận')}» bên dưới"
    answer = TYPED_CONFIRM.sub(lambda found: ("Bấm " if found.group(1) == "N" else "bấm ") + button, answer)
    return TYPED_CANCEL.sub(r"\1«Từ chối và góp ý»", answer)


def refusal(pending: dict, draft_id, presented_hash: str | None, now: datetime) -> tuple[str, bool] | None:
    """Why this confirmation cannot run, and whether the draft is dropped; None when it may run."""
    if not draft_id or str(draft_id) != pending.get("id"):
        return CHANGED, False
    if presented_hash is not None and presented_hash != draft_hash(pending):
        return CHANGED, False
    try:
        expires_at = datetime.fromisoformat(pending["expires_at"])
        if expires_at.utcoffset() is None or now >= expires_at:
            raise ValueError("expired")
    except (KeyError, TypeError, ValueError):
        return EXPIRED, True
    return None
