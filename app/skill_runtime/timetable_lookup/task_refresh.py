"""«/tkb sửa theo file»: bản nháp sửa các lớp đã đưa vào lịch nhắc cho khớp file TKB của kỳ (đổi phòng, đổi giờ, đổi
tuần học), qua bản nháp → «Cho phép một lần» như mọi lần ghi lịch.

Lệnh chạy TaskAgent với ``calendar_update`` và ``query`` = ``task_calendar.CLASS_REFRESH`` (không gọi mô hình);
``CalendarTaskMixin.calendar`` chuyển sang ``refresh_classes_from_file`` ở đây. Lượt đầu lập danh sách: mỗi lịch nhắc
Telegram của một lớp còn buổi được dựng lại từ dòng của file bằng đúng đường «đưa lớp vào lịch»
(``task_registration.registered_class_events`` + ``prepare_events``), giữ ID, tên, số phút nhắc và bản sao Google
của lịch cũ. Danh sách (trước/sau) nằm trong bản nháp (``class_refresh``, thuộc hash xác nhận). Sau «Cho phép một lần»
chỉ lịch còn y như lúc lập nháp mới được sửa; bản sao Google được cập nhật theo như mọi lần sửa.

Không đưa vào nháp: lớp không còn trong file hay bị hủy (gợi ý xóa), lớp có số buổi trong tuần khác file, lớp chỉ lưu
trong hồ sơ học tập (ghi nhận TKB) mà không có lịch nhắc.

«/tkb qldt cập nhật» đi cùng đường, nguồn là thời khóa biểu vừa đọc trên QLĐT (``portal_timetable.last``: lệnh đọc
trước khi chạy TaskAgent; ``query`` = ``task_calendar.CLASS_REFRESH_QLDT``, khóa ``class_refresh_source``). Buổi QLĐT
ghi «nghỉ» thành ngày không nhắc (EXDATE); lớp QLĐT không ghi lịch cố định thì không sửa.
"""
from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

from app.core import school_calendar
from app.core.routing_text import fold
from app.core.tasks.helpers import prepare_events, reply
from app.core.tasks.intent_schema import Intent
from app.skill_runtime.academic_registration import task_registration
from mcp_servers.services.academic_registration import timetable
from app.skill_runtime.personal_calendar import telegram_calendar
from mcp_servers.services.personal_calendar.models import is_class_event
from mcp_servers.services.study_profile import private_graph
from app.skill_runtime.timetable_lookup import portal_timetable
from mcp_servers.services.timetable_lookup import compare
from mcp_servers.services.wayfinding import next_class

# What the draft keeps of a reminder before the change: shown, and checked again before writing.
KEPT = ("id", "title", "day", "start", "end", "room", "recurrence", "excluded_starts", "notes", "class_code")
# What a change is read from: the room, the hours and the teaching weeks (kept in the notes).
COMPARED = ("start", "end", "room", "notes")
# When the hours or the weeks change, the series is rebuilt from the file: its next session, end and skipped days.
SERIES = ("day", "end_day", "start", "end", "recurrence", "excluded_starts", "notes", "periods")


def _now():
    return compare.now_local()


def _fresh(row: dict, term: str | None, now, qldt: bool = False) -> dict:
    """The reminders the file's (or QLĐT's) row would give today, by weekday (as «đưa lớp vào lịch» builds them); from
    QLĐT the meetings it marks cancelled are in the notes and stay off the series (portal_timetable.mark_cancelled)."""
    drafts = task_registration.registered_class_events([{**row, "term": row.get("term") or term}])
    if qldt:
        portal_timetable.mark_cancelled(drafts, [row])
    events, missing = prepare_events(Intent(action="calendar_add", events=drafts), str(uuid4()), now, reject_past=True)
    if missing:
        return {}
    by_day = {}
    for draft, event in zip(drafts, events):
        by_day.setdefault(draft.weekdays[0], []).append(event)
    return {day: items[0] for day, items in by_day.items() if len(items) == 1}


def plan(now=None, qldt_classes: list[dict] | None = None) -> tuple[list[dict], list[str], str | None]:
    """(changes, notes, source): each change is {"before": kept fields, "after": the reminder to save}. The source is
    the timetable file in data/tkb, or, with ``qldt_classes``, the classes just read on QLĐT ("QLĐT")."""
    now = now or _now()
    qldt = qldt_classes is not None
    if qldt:
        rows, name, term = qldt_classes, "QLĐT", portal_timetable.semester()
        gone = "không còn trong thời khóa biểu trên QLĐT"
    else:
        rows, name = timetable.load()
        if not name or not rows:
            return [], ["Chưa có file thời khóa biểu đọc được trong data/tkb."], None
        term = timetable.file_term(timetable.FOLDER / name)
        gone = "không còn trong file hoặc đã hủy"
    by_code = {row["class_code"]: row for row in rows}
    saved = [event for event in telegram_calendar.all_events()
             if is_class_event(event) and event.get("class_code") and event.get("id")
             and next_class._occurrences(event, now, now + timedelta(days=366))]
    groups: dict[str, list[dict]] = {}
    for event in saved:
        groups.setdefault(str(event["class_code"]), []).append(event)
    changes, notes = [], []
    for code, events in sorted(groups.items()):
        title = str(events[0].get("title") or f"lớp {code}")
        row = by_code.get(code)
        if row is None or "huy" in fold(str(row.get("status") or "")):
            notes.append(f"{title}: {gone}; muốn bỏ thì nhắn «xóa lịch {title}».")
            continue
        if qldt and not row.get("meetings"):
            notes.append(f"{title}: QLĐT không ghi lịch học cố định cho lớp này nên không sửa.")
            continue
        fresh = _fresh(row, term, now, qldt)
        days = [compare.saved_meeting(event) for event in events]
        if not fresh or any(day is None for day in days) or sorted(day.weekday for day in days) != sorted(fresh):
            if compare.differences([day for day in days if day], compare.file_meetings(row, term)):
                notes.append(f"{title}: số buổi hoặc thứ trong tuần khác {'QLĐT' if qldt else 'file'}; sửa tay hoặc "
                             "xóa rồi đưa lại lớp vào lịch.")
            continue
        for event, day in zip(events, days):
            new = fresh[day.weekday]
            if all((new.get(key) or None) == (event.get(key) or None) for key in COMPARED):
                continue
            after = {**event, "room": new.get("room") or ""}  # reminder minutes, Google copy and etag stay
            if any((new.get(key) or None) != (event.get(key) or None) for key in ("start", "end", "notes")):
                for key in SERIES:
                    if key in new:
                        after[key] = new[key]
                    else:
                        after.pop(key, None)
            changes.append({"before": {key: event[key] for key in KEPT if key in event}, "after": after})
    return changes, notes, name


def _line(change: dict) -> str:
    before, after = change["before"], change["after"]
    parts = []
    if (before.get("start"), before.get("end")) != (after.get("start"), after.get("end")):
        parts.append(f"giờ {str(before.get('start'))[:5]}–{str(before.get('end'))[:5]} → "
                     f"{str(after.get('start'))[:5]}–{str(after.get('end'))[:5]}")
    if (before.get("room") or "") != (after.get("room") or ""):
        parts.append(f"phòng {before.get('room') or 'chưa ghi'} → {after.get('room') or 'chưa ghi'}")
    off_before = set(school_calendar.cancelled_in_notes(str(before.get("notes") or "")))
    off_after = set(school_calendar.cancelled_in_notes(str(after.get("notes") or "")))
    weeks = lambda event: school_calendar.weeks_in_notes(str(event.get("notes") or ""))
    if weeks(before) != weeks(after) or before.get("recurrence") != after.get("recurrence") \
            or (before.get("excluded_starts") != after.get("excluded_starts") and off_before == off_after):
        first = str(after.get("notes") or "").splitlines()
        parts.append(f"tuần học: {first[0] if first else 'theo file'}")
    if off_after - off_before:
        parts.append("không nhắc buổi " + ", ".join(f"{day:%d/%m}" for day in sorted(off_after - off_before))
                     + " (nghỉ theo QLĐT)")
    if off_before - off_after:
        parts.append("nhắc lại buổi " + ", ".join(f"{day:%d/%m}" for day in sorted(off_before - off_after))
                     + " (QLĐT không còn ghi nghỉ)")
    return f"• {before.get('title')}: " + "; ".join(parts or ["cập nhật theo file"])


class ClassRefreshMixin:
    def refresh_classes_from_file(self, task, state, session):
        """«/tkb sửa theo file», and «/tkb qldt cập nhật» (``class_refresh_source`` "qldt": the classes read on QLĐT
        a moment ago by the command, portal_timetable.last)."""
        qldt = task.get("class_refresh_source") == "qldt"
        if task.get("class_refresh") is None:
            classes = portal_timetable.last() if qldt else None
            if qldt and classes is None:
                state["pending"] = None
                return reply("Chưa đọc được thời khóa biểu trên QLĐT nên chưa sửa lịch nào. Nhắn «cập nhật lịch học theo "
                             "QLĐT» để đọc lại.", "needs_information", links=[])
            changes, notes, name = plan(qldt_classes=classes)
            task["class_refresh"] = changes
            task["class_refresh_notes"] = notes
            task["class_refresh_file"] = name
        source = "thời khóa biểu trên QLĐT" if qldt else "file TKB"
        named = source if qldt else f"file TKB {task.get('class_refresh_file')}"
        changes = task["class_refresh"]
        notes = task.get("class_refresh_notes") or []
        extra = ("\nKhông đưa vào bản nháp:\n" + "\n".join("• " + note for note in notes)) if notes else ""
        if not changes:
            state["pending"] = None
            return reply(f"Không có lịch nhắc nào của lớp cần sửa theo {source}." + extra, "needs_information", links=[])
        if not task.get("confirmed"):
            task["awaiting_confirmation"] = True
            on_google = any(change["after"].get("google_copy") for change in changes)
            moved = [change["after"] for change in changes
                     if any(change["after"].get(key) != change["before"].get(key) for key in ("start", "end", "notes"))]
            check = private_graph.check_schedule_conflicts(moved) if moved else {"conflicts": [], "warnings": []}
            clash = sorted({item["other"] for item in check["conflicts"] + check["warnings"]})
            return reply(f"Sửa {len(changes)} lịch nhắc của lớp theo {named}:\n"
                         + "\n".join(_line(change) for change in changes)
                         + (f"\nLưu ý: giờ mới trùng với {', '.join(clash)}." if clash else "")
                         + extra
                         + "\nBấm «Cho phép một lần» để lưu trên máy, sửa giờ nhắc Telegram"
                         + (" và cập nhật bản trên Google Calendar" if on_google else "")
                         + ", hoặc «Hủy» để giữ nguyên. Chưa sửa lịch nào.", "awaiting_confirmation", links=[])
        current = {event["id"]: event for event in telegram_calendar.all_events()}
        ready, moved = [], []
        for change in changes:
            saved = current.get(change["before"]["id"])
            if saved and all(saved.get(key) == change["before"].get(key) for key in KEPT):
                ready.append({**change["after"], **{key: saved[key] for key in ("google_etag",) if key in saved}})
            else:
                moved.append(change["before"].get("title") or change["before"]["id"])
        note = f"\nKhông sửa vì lịch đã đổi hoặc bị xóa sau khi lập bản nháp: {', '.join(moved)}." if moved else ""
        state["pending"] = None
        if not ready:
            return reply("Chưa sửa lịch nào." + note, "needs_information", links=[])
        try:
            telegram_calendar.save_events(ready, update=True)
        except private_graph.FactConflict as exc:  # checked before saving: nothing was written
            return reply(f"{exc} Chưa sửa lịch nào.", "needs_information", links=[])
        mirrored = [event for event in ready if event.get("google_copy")]
        if mirrored:
            retry, overwrite = [], []
            note = (self.copy_to_google(mirrored, True, retry, overwrite) + self.keep_google_retry(state, retry)
                    + self.keep_google_overwrite(state, overwrite)) + note
        return reply(f"Đã sửa lịch nhắc của lớp theo {source}:\n"
                     + "\n".join(_line(change) for change in changes
                                 if change["before"]["id"] in {event["id"] for event in ready}) + note,
                     "done", links=[])
