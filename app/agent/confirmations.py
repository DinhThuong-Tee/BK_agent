"""Draft → confirm for every TaskAgent side effect: calendar saves and deletes, class registration, profile writes.

One place builds the ``confirm_draft`` action the UI renders as Xác nhận/Hủy buttons and checks a confirmation
against the draft the student saw. ``draft_hash`` (app/agent/approvals.hash_payload) covers what the preview was
made from: the understood request and the snapshot taken before any external write (prepared events, delete
targets, class selection). A confirmation that carries a hash must match it; typed "chốt" without one is still
accepted, bound to the draft ID as before. Sending email keeps its own plan + nonce (student_requests/mail_send.py).
"""
from __future__ import annotations

from datetime import datetime, timedelta

from app.agent.approvals import hash_payload

DRAFT_TTL = timedelta(minutes=15)
SNAPSHOT_KEYS = ("prepared", "delete_targets", "selection", "cancelled_class_events", "graph_conflict", "class_refresh")
CHANGED = "Bản nháp cần xác nhận đã thay đổi hoặc chưa được chọn. Hãy xem lại bản nháp trước khi chốt."
EXPIRED = "Bản nháp đã hết hạn hoặc không còn hợp lệ. Hãy lập lại bản nháp."


def draft_payload(pending: dict) -> dict:
    return {"intent": pending.get("intent"), **{key: pending[key] for key in SNAPSHOT_KEYS if key in pending}}


def draft_hash(pending: dict) -> str:
    return hash_payload(draft_payload(pending))


def confirm_action(pending: dict, now: datetime) -> dict:
    """Start (or restart) the confirmation window and describe the buttons for this draft."""
    pending["expires_at"] = (now + DRAFT_TTL).isoformat()
    conflict = bool(pending.get("graph_conflict"))
    intent = pending.get("intent") or {}
    deleting = intent.get("action") == "calendar_delete"
    dropping = intent.get("action") == "class_register" and intent.get("registration_operation") == "cancel"
    label = "Chốt thay thế" if conflict else ("Xác nhận xóa" if deleting else ("Xác nhận hủy lớp" if dropping else "Xác nhận"))
    return {"type": "confirm_draft", "draft_id": pending["id"], "expires_at": pending["expires_at"],
            "draft_hash": draft_hash(pending), "confirm_label": label, "danger": conflict or deleting or dropping}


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
