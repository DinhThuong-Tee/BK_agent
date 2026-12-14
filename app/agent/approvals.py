"""Pure approval-state transitions shared by first-party skill handlers.

This module deliberately performs no I/O. Persistence belongs to the application
repository layer; keeping transitions pure makes retries and approval checks
deterministic for both the current local store and the planned Postgres store.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID, uuid4

from app.contracts.actions import PendingAction, PendingActionStatus


def hash_payload(payload: dict) -> str:
    """Return a stable digest for the exact action payload shown for approval."""
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def create_pending_action(
    *,
    conversation_id: UUID,
    request_id: UUID,
    skill_id: str,
    action_type: str,
    payload: dict,
    preview: str,
    idempotency_key: str,
    now: datetime | None = None,
    ttl: timedelta = timedelta(minutes=10),
) -> PendingAction:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Thời điểm tạo tác vụ phải có timezone.")
    if ttl <= timedelta(0):
        raise ValueError("Thời hạn duyệt phải lớn hơn 0.")
    return PendingAction(
        id=uuid4(),
        conversation_id=conversation_id,
        request_id=request_id,
        skill_id=skill_id,
        action_type=action_type,
        status=PendingActionStatus.DRAFTED,
        payload=payload,
        preview=preview,
        payload_hash=hash_payload(payload),
        idempotency_key=idempotency_key,
        created_at=now,
        expires_at=now + ttl,
    )


def _transition(action: PendingAction, **updates) -> PendingAction:
    value = action.model_dump()
    value.update(updates)
    return PendingAction.model_validate(value)


def _require_not_expired(action: PendingAction, now: datetime) -> None:
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Thời điểm kiểm tra phải có timezone.")
    if now >= action.expires_at:
        raise ValueError("Yêu cầu đã hết hạn; cần tạo bản xem trước mới.")


def submit_for_approval(action: PendingAction) -> PendingAction:
    if action.status != PendingActionStatus.DRAFTED:
        raise ValueError("Chỉ bản nháp mới có thể gửi duyệt.")
    if hash_payload(action.payload) != action.payload_hash:
        raise ValueError("Nội dung đã thay đổi; cần tạo bản xem trước mới.")
    return _transition(action, status=PendingActionStatus.AWAITING_APPROVAL)


def decide_action(
    action: PendingAction,
    *,
    approved: bool,
    presented_hash: str,
    now: datetime | None = None,
) -> PendingAction:
    now = now or datetime.now(timezone.utc)
    if action.status != PendingActionStatus.AWAITING_APPROVAL:
        raise ValueError("Yêu cầu không còn chờ duyệt.")
    _require_not_expired(action, now)
    if presented_hash != action.payload_hash or hash_payload(action.payload) != action.payload_hash:
        raise ValueError("Nội dung đã thay đổi; cần xem lại và duyệt bản xem trước mới.")
    if approved:
        return _transition(action, status=PendingActionStatus.APPROVED, approved_at=now)
    return _transition(action, status=PendingActionStatus.REJECTED, completed_at=now)


def begin_execution(
    action: PendingAction,
    *,
    current_payload: dict,
    now: datetime | None = None,
) -> PendingAction:
    now = now or datetime.now(timezone.utc)
    if action.status != PendingActionStatus.APPROVED:
        raise ValueError("Chỉ yêu cầu đã được duyệt mới có thể thực thi.")
    _require_not_expired(action, now)
    if hash_payload(current_payload) != action.payload_hash or hash_payload(action.payload) != action.payload_hash:
        raise ValueError("Nội dung không khớp với bản đã được duyệt.")
    return _transition(action, status=PendingActionStatus.EXECUTING)


def finish_execution(
    action: PendingAction,
    *,
    outcome: Literal["succeeded", "failed", "unknown"],
    now: datetime | None = None,
) -> PendingAction:
    if action.status != PendingActionStatus.EXECUTING:
        raise ValueError("Chỉ tác vụ đang thực thi mới có thể hoàn tất.")
    now = now or datetime.now(timezone.utc)
    return _transition(action, status=PendingActionStatus(outcome), completed_at=now)
