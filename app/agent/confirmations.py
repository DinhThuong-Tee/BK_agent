"""Draft → confirm for every TaskAgent side effect: calendar saves and deletes, class registration, profile writes.

One place builds the ``confirm_draft`` action the UI renders as Xác nhận/Hủy buttons and checks a confirmation
against the draft the student saw. ``draft_hash`` (app/agent/approvals.hash_payload) covers what the preview was
made from: the understood request and the snapshot taken before any external write (prepared events, delete
targets, class or course selection, the ctt-sis course table the student saw). A confirmation that carries a hash must match it; typed "chốt" without one is still
accepted, bound to the draft ID as before. Sending email keeps its own plan + nonce (student_requests/mail_send.py).
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from app.agent.approvals import hash_payload
from app.core.clock import LOCAL_TZ
from app.core.timeutil import rrule_until, rrule_weekdays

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


def _series(event: dict, op: str) -> dict:
    """When a weekly series ends and how many times it takes place; {} when its rule does not say. A series to delete
    has no count: its snapshot starts at the first time found, not at the first of the series."""
    try:
        rule = event["recurrence"][0]
        until = rrule_until(rule)
        if until is None:
            return {}
        last = until.astimezone(LOCAL_TZ).date()
        found = {"until": last.isoformat()}
        if op == "delete" or event.get("week_start") or event.get("week_end"):  # a class kept to some weeks: no count
            return found
        first = date.fromisoformat(event["day"])
        weekdays = set(rrule_weekdays(rule)) or {first.weekday()}
        skipped = {str(start)[:10] for start in event.get("excluded_starts") or []}
        days = (first + timedelta(days=step) for step in range(max(0, min((last - first).days, 400) + 1)))
        found["count"] = sum(day.weekday() in weekdays and day.isoformat() not in skipped for day in days)
        return found
    except (KeyError, IndexError, TypeError, ValueError):
        return {}


def draft_changes(pending: dict) -> list[dict]:
    """The calendar events a draft adds, changes or deletes, for the confirm card's list and week view: only title
    and times, read from the snapshot the hash covers (``prepared`` / ``delete_targets``), and for an edit the time the
    event had (``before``, kept by the calendar when it drafts the edit). Other drafts: []."""
    intent = pending.get("intent") or {}
    op = CALENDAR_OPS.get(intent.get("action"))
    if op is None:
        return []
    events = pending.get("delete_targets") if op == "delete" else pending.get("prepared")
    if op == "update" and pending.get("one_occurrence"):
        events = (events or [])[-1:]  # the series before it only skips that day
    before = pending.get("before") if op == "update" else None
    changes = []
    for event in events or []:
        if not isinstance(event, dict) or not str(event.get("title") or "").strip():
            continue
        # A snapshot to delete names its series even when only the times listed go.
        weekly = bool(event.get("recurrence") or event.get("weekdays")) and (op != "delete" or bool(intent.get("delete_series")))
        change = {"op": op, "title": str(event["title"])[:200],
                  "start": _when(event.get("start"), event.get("day")),
                  "end": _when(event.get("end"), event.get("end_day") or event.get("day")),
                  "weekly": weekly, **(_series(event, op) if weekly else {})}
        if isinstance(before, dict):
            was = {"was_start": _when(before.get("start"), before.get("day")),
                   "was_end": _when(before.get("end"), before.get("end_day") or before.get("day"))}
            if (was["was_start"], was["was_end"]) != (change["start"], change["end"]):
                change.update(was)
        changes.append(change)
    return changes[:MAX_CHANGES]


def effect(pending: dict) -> str | None:
    """What allowing the draft writes and where, for the card's line above its buttons; None for a draft it does not
    know. Google is named only when the draft itself says its events are there."""
    intent = pending.get("intent") or {}
    action = intent.get("action")

    def rows(key: str) -> list[dict]:
        return [item for item in pending.get(key) or [] if isinstance(item, dict)]

    if removed := rows("cancelled_class_events"):
        google = any(event.get("origin") == "google" or event.get("google_copy") for event in removed)
        return f"Gỡ {len(removed)} lịch của lớp đã hủy khỏi " + _places(google, any(event.get("origin") != "google" for event in removed))
    if refreshed := rows("class_refresh"):
        google = any((change.get("after") or {}).get("google_copy") for change in refreshed)
        return f"Sửa {len(refreshed)} lịch nhắc của lớp trong " + _places(google)
    if pending.get("mirror_ids"):
        return "Thêm các lịch này vào Google Calendar"
    on_google = intent.get("calendar_provider") == "google"
    if action == "calendar_delete" and (targets := rows("delete_targets")):
        count = len(targets) + len(rows("google_targets"))
        google = on_google or bool(pending.get("touches_google"))
        return f"Xóa {count} lịch khỏi " + _places(google, not on_google)
    if action in {"calendar_add", "calendar_update"} and (events := rows("prepared")):
        google = on_google or any(event.get("google_copy") for event in events)
        if action == "calendar_update":
            return "Sửa lịch này trong " + _places(google, not on_google)
        return f"Ghi {len(events)} lịch vào " + _places(google, not on_google)
    if action in {"class_register", "course_register"}:
        verb = "hủy" if intent.get("registration_operation") == "cancel" else "đăng ký"
        what, where = ("lớp", "cổng QLĐT") if action == "class_register" else ("học phần", "ctt-sis")
        return f"Gửi yêu cầu {verb} {what} trên {where} của trường"
    if action == "index_document":
        return "Ghi vào hồ sơ học tập trên máy"
    return None


def _places(google: bool, device: bool = True) -> str:
    return " và ".join([*(["lịch trên máy"] if device else []), *(["Google Calendar"] if google else [])])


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
            "changes": draft_changes(pending), "effect": effect(pending)}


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
    return TYPED_CANCEL.sub(r"\1«Hủy bản nháp»", answer)


def _past(expires_at, now: datetime) -> bool:
    """Whether a draft's deadline is over; one that cannot be read counts as over."""
    try:
        deadline = datetime.fromisoformat(expires_at)
        return deadline.utcoffset() is None or now >= deadline
    except (TypeError, ValueError):
        return True


def open_draft(state: dict, now: datetime) -> dict | None:
    """The draft whose card is waiting when a turn starts, for ``closed_draft`` at its end. Its flags are read here:
    the turn changes the same record."""
    task = state.get("pending") or {}
    allowed = bool(task.get("confirmed") or task.get("confirmed_at"))
    if not task.get("id") or not (allowed or task.get("awaiting_confirmation")):
        return None
    return {"task": task, "allowed": allowed, "expired": not allowed and _past(task.get("expires_at"), now)}


def closed_draft(opened: dict | None, state: dict, action: str, task_status: str | None, now: datetime) -> dict | None:
    """What this turn did to that draft (app/schemas.ClosedDraft), saved with the answer so the card shows it again
    from the history. None: the draft still waits, or an earlier answer already holds its result."""
    if not opened:
        return None
    task, pending = opened["task"], state.get("pending") or {}
    allowed = opened["allowed"] or bool(task.get("confirmed") or task.get("confirmed_at"))
    if (state.get("uncertain_task") or {}).get("id") == task["id"]:
        status = "unknown"
    elif pending.get("id") == task["id"]:
        if not pending.get("confirmed"):
            return None  # not pressed yet, or the skill asks for consent again
        status = "unfinished"
    elif opened["expired"]:
        status = "expired"
    elif action == "cancel":
        status = "cancelled"
    elif allowed:
        if action not in {"confirm", "resume"}:
            return None  # allowed earlier and put aside by other work: the record of that turn stays
        # A new draft right after an allowed one follows a finished write (the calendar of classes just cancelled).
        followed = bool(pending) and task_status == "awaiting_confirmation"
        status = "done" if task_status == "done" or followed else ("unknown" if task_status == "interrupted" else "unfinished")
    else:
        status = "expired" if action == "confirm" else "replaced"
    at = task.get("confirmed_at") if status in {"done", "unfinished", "unknown"} else None
    return {"draft_id": str(task["id"]), "status": status, "at": at or now.isoformat()}


def refusal(pending: dict, draft_id, presented_hash: str | None, now: datetime) -> tuple[str, bool] | None:
    """Why this confirmation cannot run, and whether the draft is dropped; None when it may run."""
    if not draft_id or str(draft_id) != pending.get("id"):
        return CHANGED, False
    if presented_hash is not None and presented_hash != draft_hash(pending):
        return CHANGED, False
    return (EXPIRED, True) if _past(pending.get("expires_at"), now) else None
