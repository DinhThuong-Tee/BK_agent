"""Registration mixin: choose classes and register them on QLĐT for the student.

Class registration: codes (or course codes, with the semester timetable in data/tkb/ or a pasted
class table) → a clash-free selection → preview and 'chốt' → the app opens QLĐT in the student's
Chrome, ticks the classes in "Bước 1", opens the confirmation in "Bước 2" and stops at reCAPTCHA →
the student ticks reCAPTCHA and says 'tiếp tục' → the app presses "Xác nhận" and reads "KQ đăng ký".
Course registration ("Đăng ký học phần" on ctt-sis) is ``CourseRegistrationMixin`` (task_courses.py), inherited.
"""
from __future__ import annotations

import logging
import re
from collections import Counter
from datetime import datetime, timedelta
from uuid import uuid4

from app.core.tasks import intents as task_intents
from app.core.tasks import intent_schema
from app.core.clock import LOCAL_TZ
from app.core.codes import SEMESTER, SEMESTER_HINT, normalize_code
from app.core.routing_text import rule_text
from app.core.tasks.helpers import now_local, reply
from mcp_servers.services.academic_registration import class_table, timetable, timetable_card
from app.skill_runtime.academic_registration.qldt_portal import portal
from app.skill_runtime.academic_registration.task_courses import CourseRegistrationMixin
from app.skill_runtime.personal_calendar import calendar_store
from app.skill_runtime.study_profile.task_profile import PORTAL_MARKS
from mcp_servers.services.study_profile import course_checks, private_graph, schedule_times

logger = logging.getLogger(__name__)
LABELS = {"registered": "đăng ký thành công", "already_registered": "đã đăng ký thành công từ trước", "full": "hết chỗ, không đăng ký được",
          "not_submitted": "vẫn ở “Đã chọn”, chưa được gửi", "cancelled": "đã hủy", "cancel_pending": "vẫn ở “Yêu cầu hủy”, chưa được gửi",
          "not_registered": "không có trong danh sách đã đăng ký", "unknown": "chưa đọc được kết quả; xem cột “KQ đăng ký” trên cổng"}
DONE = {"registered", "already_registered", "cancelled", "not_registered"}
CONSENT_MINUTES = 30  # a 'chốt' older than this is shown again before the portal is touched


def consent_is_stale(task):
    try:
        confirmed_at = datetime.fromisoformat(task["confirmed_at"])
        return confirmed_at.utcoffset() is None or now_local() - confirmed_at > timedelta(minutes=CONSENT_MINUTES)
    except (KeyError, TypeError, ValueError):
        return True  # no timestamp (a draft confirmed before this check existed): ask again


def clean(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def profile_report(codes, semester):
    """Notes from the study profile (known failures, and a credit limit that could not be checked or only in
    part: never shown as checked), and whether the credit limit saved there is exceeded."""
    report = course_checks.academic_check([{"course_code": code} for code in codes], semester)
    notes = ["Theo hồ sơ học tập: " + failure for failure in report.get("failures", [])]
    if report.get("credit_limit_note"):
        notes.append("Theo hồ sơ học tập: " + report["credit_limit_note"] + ".")
    return notes, bool(report.get("credit_limit_exceeded"))


SKIP_REASONS = {"not_found": "không tìm thấy ở Bước 1 trên cổng",
                "unavailable": "không chọn được trên cổng (đầy hoặc không mở cho bạn)",
                "portal_warning": "cổng báo khi tích"}


def skipped_lines(skipped):
    """One line per class the portal step left out, with the portal's own notice when there is one."""
    return [f"• {entry['code']}: {SKIP_REASONS.get(entry['status'], 'không tích được')}"
            + (": " + "; ".join(entry["messages"]) if entry.get("messages") else "") for entry in skipped or []]


def portal_open():
    """A page of the school is being read, or its window waits for the student (signing in, a registration step)."""
    return portal.busy.locked() or portal.context is not None and not portal.context_closed


def close_portal():
    """App shutdown: close the QLĐT browser window if one was opened."""
    portal.close()


def class_rows(state, semester=None):
    """Classes pasted or photographed in this chat first, then the timetable file of that semester."""
    rows = {row["class_code"]: row for row in state.get("class_table", [])}
    sheet, _ = timetable.load(semester=semester)
    for row in sheet:
        rows.setdefault(row["class_code"], row)
    return list(rows.values())


REGISTERED = {"registered", "already_registered"}
WEEKDAYS = {"T2": 0, "T3": 1, "T4": 2, "T5": 3, "T6": 4, "T7": 5, "CN": 6}
# "Nhắc mình đi học các lớp này", "thêm lớp vừa đăng ký vào lịch": the classes the portal just registered.
REGISTERED_REFERENCE = r"\b(?:cac|nhung|may)\s+lop\s+(?:nay|do|vua|da|minh vua|em vua|toi vua)\b|\blop\s+(?:vua|da)\s+(?:dang ky|dk)\b"


def remember_registered(state, results, selection, table, term=None):
    """The classes the portal registered, with their meetings and term, for a calendar request that follows
    (T-X-05) and for the clash check of a later registration in the same term (registered_rows)."""
    by_class = {row["class_code"]: row for row in table}
    courses = {entry["class_code"]: entry.get("course_code") for entry in selection}
    kept = []
    for row in results:
        if row.get("status") not in REGISTERED:
            continue
        found = by_class.get(row["code"], {})
        kept.append({"class_code": row["code"], "course_code": courses.get(row["code"]) or found.get("course_code"),
                     "kind": found.get("kind"), "status": row["status"], "meetings": found.get("meetings", []),
                     "term": term})
    if kept:
        state["last_registration"] = kept[:20]
    else:
        state.pop("last_registration", None)


def day_block(meeting):
    """The meeting's periods on the whole-day scale of ``timeutil.PERIOD_TIMES`` (tiết 1-14), as "first-last".

    QLĐT numbers periods within the session: an afternoon (C) class "Tiết 4-6" is tiết 10-12 of the day, not the
    morning's 4-6, and an evening (T) "Tiết 1-2" is tiết 13-14."""
    periods = meeting.get("periods")
    if not periods:
        return None
    first, last = periods
    session = meeting.get("session")
    if session == "C" and last <= 6:
        first, last = first + 6, last + 6
    elif session == "T" and last <= 2:
        first, last = first + 12, last + 12
    elif session == "T" and first < 13:
        return None  # the evening has only tiết 13-14
    return f"{first}-{last}"


def registered_rows(state, term):
    """Classes this chat registered before, as rows for check_selection: those of ``term``, or, when either term is
    unknown, all of them (a clash warning is advice; a missed clash is not)."""
    return [row for row in state.get("last_registration") or []
            if row.get("meetings") and (not term or not row.get("term") or str(row["term"]) == str(term))]


def registered_class_events(registered):
    """Weekly class events from the registered classes' meetings ("Đưa TKB vào lịch", skill_specs 7.3).

    A meeting with clock times, or periods of the day (tiết 1-14, ``day_block``, times from ``timeutil.PERIOD_TIMES``),
    gets its time; any other is left without a start so the calendar asks for it instead of guessing. Its teaching
    weeks go in the notes; when the term's school year is in config/school_calendar.yaml the series starts at the first
    meeting and the calendar ends it at the last one and leaves out the weeks off and the holidays
    (``helpers.class_weeks``). Otherwise the end date is asked as for every weekly event."""
    from app.core import school_calendar
    from app.core.timeutil import period_span
    events = []
    for entry in registered:
        for meeting in entry.get("meetings") or []:
            weekday = WEEKDAYS.get(str(meeting.get("weekday", "")).upper())
            if weekday is None:
                continue
            event = {"title": " ".join(part for part in ("Học", entry.get("course_code") or "", entry.get("kind") or "",
                                                         f"lớp {entry['class_code']}") if part),
                     "weekdays": [weekday], "event_kind": "class", "category": "study",
                     "course_code": entry.get("course_code"), "class_code": entry["class_code"]}
            if meeting.get("room"):  # wayfinding: the next class's room, and the walk between two classes
                event["room"] = str(meeting["room"]).strip()[:200]
            block = day_block(meeting)
            if meeting.get("clock"):  # printed clock times are exact; a period block is only derived
                event["start"], event["end"] = meeting["clock"]
            elif period_span(block):
                event["periods"] = block
            if meeting.get("weeks"):
                event["notes"] = "Tuần học: " + class_table.compact_weeks(meeting["weeks"])
                year = school_calendar.year_of_term(entry.get("term"))
                series = school_calendar.class_series(year, meeting["weeks"], [weekday]) if year else None
                if series:
                    event["day"] = series.first
            events.append(intent_schema.EventDraft.model_validate(event))
    return events


def calendar_clashes(selection, by_class, term):
    """One note for each selected class that overlaps an event saved on this computer ("Đi làm thêm" every Tuesday).

    Advice, as a clash between two classes: the student decides on the card. A meeting without a time or weeks, or a
    term whose school year has no plan in config/school_calendar.yaml, has no dates to compare and is left out;
    Google is not read here. The class's own events ("Đưa TKB vào lịch") are not a clash."""
    from app.core import school_calendar
    from app.core.timeutil import period_span
    year = school_calendar.year_of_term(term)
    if year is None:
        return []
    saved = {event["id"]: event for event in [*private_graph.schedule(), *calendar_store.all_events()]}
    notes = []
    for entry in selection:
        code, found = entry["class_code"], {}
        for meeting in by_class.get(code, {}).get("meetings") or []:
            weekday = WEEKDAYS.get(str(meeting.get("weekday", "")).upper())
            # Periods without a session (sáng/chiều) do not say the time of day: no clash is claimed from them.
            clock = meeting.get("clock") or (period_span(day_block(meeting)) if meeting.get("session") else None)
            series = school_calendar.class_series(year, meeting.get("weeks") or [], [weekday]) if weekday is not None else None
            if not clock or series is None:
                continue
            start, end = (datetime.strptime(value[:5], "%H:%M").time() for value in clock)
            spans = [(datetime.combine(day, start, LOCAL_TZ), datetime.combine(day, end, LOCAL_TZ)) for day in series.dates]
            for event in saved.values():
                if str(event.get("class_code") or "") == code:
                    continue
                taken = schedule_times.readable_occurrences(event, spans[0][0], spans[-1][1])
                hits = [left for left, right in taken if any(left < stop and right > begin for begin, stop in spans)]
                if hits:
                    found.setdefault(event.get("title") or "một lịch", set()).update(hits)
        for title, hits in found.items():
            more = f" và {len(hits) - 1} buổi khác" if len(hits) > 1 else ""
            notes.append(f"Lớp {code} trùng giờ với “{clean(title)}” trong lịch cá nhân: {min(hits):%H:%M %d/%m/%Y}{more}.")
    return notes


def timetable_into_profile(intent, question, image_text):
    """A class table pasted or photographed for «ghi nhận» (study-profile) becomes class events read by code, with
    their teaching weeks, as for the calendar (hướng 1): the model's own class events for those rows are replaced, its
    other events stay. Nothing changes when no class row is read."""
    rows = [row for row in class_table.parse("\n".join([question, image_text])) if row.get("meetings")]
    if not rows:
        return
    built = registered_class_events([{**row, "term": intent.semester} for row in rows])
    if built:
        codes = {row["class_code"] for row in rows}
        kept = [event for event in intent.events if event.event_kind != "class" and event.class_code not in codes]
        intent.events = built + kept


class RegistrationTaskMixin(CourseRegistrationMixin):
    def before_intent(self, intent, state, question, image_text):
        """Keep the latest class table copied or photographed from QLĐT, and the cohort (K70…) it was asked for.

        A calendar request about the classes just registered gets their meetings as events (handoff
        academic-registration → personal-calendar, T-X-05), when the model did not give times itself."""
        if (intent.action == "calendar_add" and state.get("last_registration")
                and re.search(REGISTERED_REFERENCE, rule_text(question))
                and not any(event.start or event.periods for event in intent.events)):
            built = registered_class_events(state["last_registration"])
            if built:
                intent.events = built
            return
        if intent.action == "index_document":
            if intent.query != PORTAL_MARKS:  # marks read on ctt-sis: a class table the chat still holds is not part of them
                timetable_into_profile(intent, question, image_text)
            return
        if intent.action not in {"course_register", "class_register"}:
            return
        rows = class_table.parse("\n".join([question, image_text]))
        if rows:
            state["class_table"] = rows[:500]
        cohort = class_table.cohort_tokens(question)
        if cohort:
            state["registration_cohort"] = cohort  # prefer classes whose note names it
        choice = task_intents.option_choice(question)
        if choice and state.get("draft_options"):
            state["draft_options"]["choice"] = choice  # "Phương án 2": registration() takes that option
            return
        state.pop("draft_options", None)
        wishes = class_table.time_wishes(question)
        if any(wishes[key] for key in ("avoid", "less", "prefer", "compact")) or class_table.COURSE_CODE.search(question.upper()):
            # A new request sets the spans to avoid; a reply such as "kỳ 20261" keeps those of the request.
            state["registration_wishes"] = wishes
            state["registration_wishes_text"] = " ".join(question.split())[:300]  # for the card to plan again

    def registration(self, intent, state, session):
        if intent.action not in {"course_register", "class_register"}:
            return reply("Bạn muốn mình thực hiện thao tác nào?", "needs_information")
        if intent.semester and not SEMESTER.fullmatch(intent.semester):
            return reply(f"Mình chưa xác định được học kỳ “{intent.semester}”. {SEMESTER_HINT}", "needs_information")
        task = state["pending"]
        cancel = intent.registration_operation == "cancel"
        if intent.action == "course_register" and task.get("selection"):
            return self.course_submission(intent, state, task)
        if intent.action == "class_register" and task.get("selection"):
            return self.class_registration(intent, state, task, class_rows(state, intent.semester or task.get("term")))
        items, invalid = [], []
        for index, item in enumerate(intent.registrations, 1):
            entry = {}
            for key in ("course_code", "class_code"):
                if getattr(item, key):
                    try:
                        entry[key] = normalize_code(getattr(item, key))
                    except ValueError:
                        invalid.append(f"{getattr(item, key)} (mục {index})")
            if entry:
                entry["title"] = item.title
                items.append(entry)
        if invalid:
            return reply("Mã không hợp lệ: " + ", ".join(invalid) + ". Mã chỉ gồm chữ, số, dấu chấm hoặc gạch dưới.", "needs_information")
        if intent.action == "course_register":
            return self.course_registration(intent, state, task, items, cancel)
        table = class_rows(state, intent.semester)
        by_class = {row["class_code"]: row for row in table}
        term_note = timetable.missing_term_note(intent.semester)
        notes = [term_note] if term_note else []
        if not table and not (items and not any(entry.get("class_code") for entry in items)):
            # A timetable file that is there but unreadable is named, not silently skipped (the course path says it below).
            unreadable = timetable.unreadable_note(intent.semester)
            if unreadable:
                notes.append(unreadable)
        if items and not any(entry.get("class_code") for entry in items):
            if cancel:
                return reply("Cần mã lớp cần hủy (6 chữ số), không phải mã học phần.", "needs_information")
            courses = [entry["course_code"] for entry in items]
            if not any(row.get("course_code") in courses for row in table):
                unreadable = timetable.unreadable_note(intent.semester)
                return reply((term_note + "\n" if term_note else "") + (unreadable + "\n" if unreadable else "")
                             + "Mình chưa có thời khóa biểu chứa " + ", ".join(courses) + ". " + timetable.SEND_FILE
                             + " Hoặc dán/chụp bảng lớp ở Bước 1 trên QLĐT, hay nhắn thẳng mã lớp.", "needs_information")
            offered = state.get("draft_options") or {}
            if offered.get("choice") and offered.get("courses") == courses:
                # skill_specs 7.2 step 6: the option the student picked becomes the draft.
                choice = offered["choice"]
                if choice > len(offered["options"]):
                    offered.pop("choice")
                    return reply(f"Chỉ có {len(offered['options'])} phương án. Bạn chọn phương án nào (1–{len(offered['options'])})?",
                                 "needs_information")
                state.pop("draft_options")
                items = [dict(entry) for entry in offered["options"][choice - 1]]
                notes = [*offered.get("notes", []), f"Theo phương án {choice} bạn chọn."]
            else:
                plan, wish_notes = class_table.plan_with_wishes(courses, table, state.get("registration_cohort", ()),
                                                                state.get("registration_wishes"))
                notes.extend(wish_notes)
                if not plan["selection"]:
                    return reply("Chưa chọn được lớp:\n" + "\n".join("• " + note for note in notes), "needs_information")
                if len(plan["options"]) > 1:
                    options = [[{"class_code": row["class_code"], "course_code": row.get("course_code")} for row in option]
                               for option in plan["options"]]
                    state["draft_options"] = {"action": "class_register", "courses": courses, "options": options, "notes": notes}
                    return reply(self.options_preview(plan, by_class, notes, intent.semester), "needs_information", links=[],
                                 actions=[timetable_card.card(
                                     plan["options"], table, intent.semester, courses=courses, notes=notes,
                                     wishes=state.get("registration_wishes_text", "") if state.get("registration_wishes") else "",
                                     cohort=" ".join(state.get("registration_cohort", ())))])
                items = [{"class_code": row["class_code"], "course_code": row.get("course_code")} for row in plan["selection"]]
        missing = [entry.get("title") or entry.get("course_code") or "một mục" for entry in items if not entry.get("class_code")]
        if not items or missing:
            return reply("Mình cần mã lớp" + (f" cho: {', '.join(missing)}." if missing else ".")
                         + " Mã lớp có 6 chữ số (ví dụ 162558), khác mã học phần (ví dụ IT3083). Bạn cũng có thể chỉ nêu mã học phần để mình chọn lớp từ thời khóa biểu.",
                         "needs_information")
        for entry in items:
            row = by_class.get(entry["class_code"], {})
            entry["course_code"] = entry.get("course_code") or row.get("course_code")
            entry["kind"] = row.get("kind")
        # The term the student named wins; otherwise the timetable rows tell it. It is checked against the term the
        # portal has open, and drives the credit-limit check (review #15).
        terms = Counter(by_class[entry["class_code"]].get("term") for entry in items if by_class.get(entry["class_code"], {}).get("term"))
        term = intent.semester or (terms.most_common(1)[0][0] if terms else None)
        if not cancel:
            # A class missing from the class table or timetable of that term is a wrong code, not a warning: no
            # draft is made for it (skill_specs E8). Without any table the codes cannot be checked, so the draft
            # still goes ahead with the note below.
            unknown = [entry["class_code"] for entry in items if table and entry["class_code"] not in by_class]
            if unknown:
                return reply("Mình không thấy lớp " + ", ".join(unknown) + " trong thời khóa biểu" + (f" kỳ {term}" if term else "")
                             + " hay bảng lớp bạn đã gửi, nên chưa lập bản nháp. Bạn kiểm tra lại mã lớp (6 chữ số) giúp mình; "
                             "nếu lớp có thật trên cổng, hãy dán hoặc chụp dòng lớp đó ở Bước 1 trên QLĐT.", "needs_information")
            notes.extend(class_table.check_selection(items, table, registered_rows(state, term)))
            notes.extend(calendar_clashes(items, by_class, term))
            if not table:
                notes.append("Chưa có thời khóa biểu hay bảng lớp nên chưa kiểm tra được lớp đầy, lớp TN và trùng lịch; cổng sẽ tự báo khi tích chọn.")
            courses = sorted({entry["course_code"] for entry in items if entry.get("course_code")})
            if courses:
                failures, over_limit = profile_report(courses, term)
                if over_limit:
                    # The student's own credit limit is a hard stop; prerequisites stay advice (skill_specs 7.2 A4).
                    return reply("Chưa lập bản nháp vì vượt giới hạn tín chỉ trong hồ sơ học tập của bạn:\n"
                                 + "\n".join("• " + failure for failure in failures)
                                 + "\nHãy bỏ bớt học phần rồi gửi lại, hoặc cập nhật giới hạn tín chỉ trong hồ sơ nếu số đã lưu không còn đúng.",
                                 "needs_information")
                notes.extend(failures)
        # TN classes first, as the guide requires.
        task["selection"] = sorted(items, key=lambda entry: entry.get("kind") != "TN")
        task["notes"] = notes
        task["term"] = term
        return self.class_registration(intent, state, task, table)

    def class_registration(self, intent, state, task, table):
        # Previews carry notes from a pasted or photographed class table: replies use links=[] (review #39).
        cancel = intent.registration_operation == "cancel"
        selection = task["selection"]
        codes = [entry["class_code"] for entry in selection]
        if task.get("confirmed") and consent_is_stale(task):
            # Seats, the timetable or the open term may have changed since 'chốt': show the draft again (review #35).
            task["confirmed"] = False
            for key in ("portal_phase", "portal_codes", "confirmed_at"):
                task.pop(key, None)
            task["awaiting_confirmation"] = True
            notes = [f"Lần chốt trước đã quá {CONSENT_MINUTES} phút; chỗ trống, thời khóa biểu hoặc đợt đăng ký có thể đã đổi. "
                     "Hãy xem lại rồi chốt lại.", *task.get("notes", [])]
            return reply(self.selection_preview(selection, {row["class_code"]: row for row in table}, notes, cancel, task.get("term")),
                         "awaiting_confirmation", links=[])
        if not task.get("confirmed"):
            task["awaiting_confirmation"] = True
            return reply(self.selection_preview(selection, {row["class_code"]: row for row in table}, task.get("notes", []), cancel, task.get("term")),
                         "awaiting_confirmation", links=[])
        operation = "cancel" if cancel else "register"
        if task.get("portal_phase") == "captcha":
            result = portal.run("submit", task["portal_codes"], operation)
        else:
            result = portal.run("prepare", codes, operation, task.get("term"))
        status = result.get("status")
        if status == "authentication_required":
            return reply("Mình đã mở cổng QLĐT trong cửa sổ trình duyệt. Hãy đăng nhập bằng tài khoản Office 365 của trường trong cửa sổ đó "
                         "(không gửi mật khẩu vào chat), rồi nhắn 'tiếp tục'.", "authentication_required")
        if status == "captcha_required":
            task["portal_phase"] = "captcha"
            task["portal_codes"] = result.get("codes", task.get("portal_codes", codes))
            if result.get("skipped"):
                task["portal_skipped"] = result["skipped"]
            task["expires_at"] = (now_local() + timedelta(minutes=15)).isoformat()
            verb = "đánh dấu hủy" if cancel else "tích chọn"
            left_out = ""
            if task.get("portal_skipped"):
                # The draft the student confirmed is not what will be sent: say so before reCAPTCHA (REG-08).
                left_out = ("\nCác lớp sau không tích được nên sẽ KHÔNG được gửi:\n" + "\n".join(skipped_lines(task["portal_skipped"]))
                            + "\nNếu không muốn gửi thiếu (ví dụ thiếu lớp TN đi kèm), bấm “Đóng” trên cổng và nhắn 'hủy'.")
            return reply(f"Mình đã {verb} các lớp {', '.join(task['portal_codes'])} trên cổng và mở hộp “Bạn chắc chắn muốn đăng ký?”."
                         + left_out + "\n"
                         "Việc của bạn: tích ô “Tôi không phải là người máy” (reCAPTCHA) trong cửa sổ trình duyệt, rồi nhắn 'tiếp tục'. "
                         "Mình sẽ bấm “Xác nhận” và đọc kết quả. Muốn dừng: bấm “Đóng” trên cổng và nhắn 'hủy'.", "waiting", links=[])
        if status == "confirmation_closed":
            task.pop("portal_phase", None)
            return reply("Hộp xác nhận trên cổng đã đóng và cột “KQ đăng ký” chưa ghi nhận lớp nào của bản nháp, nên chưa gửi gì "
                         "(mình đã bấm “Hủy thay đổi” để bỏ các lớp đang tích). Nhắn 'tiếp tục' để mình tích lại và mở lại hộp xác nhận.", "waiting")
        if status == "busy":
            # Nothing ran for this chat: the confirmed draft stays so 'tiếp tục' can run it (review F023).
            return reply(result.get("message") or "Cổng QLĐT đang bận; chưa gửi gì. Đợi một lát rồi nhắn 'tiếp tục'.", "waiting")
        if status == "stray_pending":
            # Nothing was sent and the draft is unchanged: it stays so 'tiếp tục' can run it once Bước 2 is clear.
            task.pop("portal_phase", None)
            return reply("Ở Bước 2 trên cổng đang có lớp ngoài bản nháp chờ gửi: " + ", ".join(result.get("codes", []))
                         + ". Nút “Xác nhận” của cổng sẽ gửi cả các lớp này, nên mình dừng lại; chưa gửi gì. "
                         + ("Mình đã bấm “Hủy thay đổi”; nhắn 'tiếp tục' để làm lại." if result.get("undone")
                            else "Hãy bấm “Hủy thay đổi” trên cổng (Bước 1), rồi nhắn 'tiếp tục'."), "waiting")
        state["pending"] = None
        if status == "timeout":
            # The browser may still finish the step: the outcome is unknown, so nothing is sent again automatically.
            return reply((result.get("message") or "Cổng QLĐT không phản hồi; kết quả chưa rõ.")
                         + " Mình không tự gửi lại; muốn làm tiếp thì yêu cầu đăng ký lại sau khi đã xem cổng.", "interrupted")
        if status == "finished":
            if not cancel:
                remember_registered(state, result["results"], selection, table, task.get("term"))
            answer = self.portal_results(result["results"], selection, task.get("portal_skipped"))
            return self.class_removal_offer(state, result["results"], task.get("term"), answer) if cancel else answer
        undo = (" Mình đã bấm “Hủy thay đổi” để bỏ các lớp vừa tích." if result.get("undone")
                else " Mình không bấm được “Hủy thay đổi”: hãy bấm nút đó trên cổng (Bước 1) để bỏ các lớp đang tích, kẻo chúng bị gửi kèm lần sau.")
        messages = {
            "wrong_term": f"Cổng đang mở đăng ký kỳ {result.get('term')}, khác kỳ {task.get('term')} của bản nháp. Chưa tích lớp nào.",
            "not_found": f"Không tìm thấy lớp {result.get('code')} ở Bước 1 trên cổng. Dừng lại; chưa gửi gì." + undo,
            "unavailable": result.get("message") or (f"Lớp {result.get('code')} không chọn được trên cổng (đầy hoặc không mở cho bạn). Dừng lại; chưa gửi gì." + undo),
            "portal_warning": "Cổng báo khi tích lớp {}:\n".format(result.get("code")) + "\n".join("• " + text for text in result.get("messages", []))
                              + "\nChưa gửi gì." + undo + " Hãy đổi lớp rồi yêu cầu lại.",
            "mismatch": result.get("message", "Trang QLĐT khác hướng dẫn; mình dừng lại, chưa gửi gì."),
        }
        if task.get("portal_phase") == "captcha" and status == "unavailable":
            return reply("Mất kết nối với cửa sổ cổng sau khi bấm xác nhận nên chưa đọc được kết quả. Hãy xem cột “KQ đăng ký” ở Bước 2 trên cổng; "
                         "mình không tự gửi lại.", "interrupted")
        message = messages.get(status, result.get("message", "Chưa thực hiện được trên cổng; chưa gửi gì."))
        if len(result.get("skipped") or []) > 1:
            message += "\nKhông lớp nào trong bản nháp tích được:\n" + "\n".join(skipped_lines(result["skipped"]))
        return reply(message, "needs_information" if status != "unavailable" else "unavailable",
                     links=[])  # portal notices are the portal's text: their addresses stay plain (review #39)

    def class_removal_offer(self, state, results, term, answer):
        """After the portal's receipt of a cancellation: draft the removal of the cancelled classes' calendar entries.

        The calendar skill (``class_removal_draft``, personal_calendar) finds the reminders and Google events the app
        made for those classes; the draft waits for 'chốt' like any calendar delete. The portal write is already
        done here, so a failure to read the calendar only adds a note: it never turns the receipt into an error."""
        cancelled = [row["code"] for row in results if row.get("status") == "cancelled"]
        drafter = getattr(self, "class_removal_draft", None)
        if not cancelled or drafter is None:
            return answer
        try:
            found = drafter(cancelled, term)
        except Exception:
            logger.exception("calendar entries of cancelled classes not read")
            return reply(answer.answer + "\n\nChưa đọc được lịch của các lớp vừa hủy; nếu đã đưa lớp vào lịch, hãy tự xóa lịch đó.",
                         answer.task_status, links=[])
        if not found:
            return answer
        events, preview = found
        draft = intent_schema.Intent(action="calendar_delete").model_dump(mode="json")
        state["pending"] = {"id": str(uuid4()), "intent": draft, "cancelled_class_events": events, "awaiting_confirmation": True}
        return reply(answer.answer + "\n\n" + preview, "awaiting_confirmation", links=[])

    @staticmethod
    def portal_results(results, selection, skipped=None):
        courses = {entry["class_code"]: entry.get("course_code") for entry in selection}
        lines = [f"• {row['code']}" + (f" ({courses[row['code']]})" if courses.get(row["code"]) else "") + f": {LABELS.get(row['status'], LABELS['unknown'])}"
                 for row in results]
        success = all(row["status"] in DONE for row in results) and not skipped
        left_out = ("\nKhông gửi (không tích được trên cổng):\n" + "\n".join(skipped_lines(skipped))) if skipped else ""
        return reply("Kết quả trên cổng QLĐT (cột “KQ đăng ký”):\n" + "\n".join(lines) + left_out
                     + "\nNhớ đăng xuất khỏi cổng khi xong.", "done" if success else "partial", links=[])

    @staticmethod
    def options_preview(plan, by_class, notes, term=None):
        """Up to three numbered clash-free options to choose from (skill_specs 7.2 step 6); nothing is drafted yet."""
        parts = [f"Có nhiều cách xếp lớp không trùng lịch{f' kỳ {term}' if term else ''}. Các phương án khác nhau nhiều nhất:"]
        shown = timetable_card.card(plan["options"], list(by_class.values()), term)
        parts.append(timetable_card.brief(plan["options"], shown))  # the weekly grids are the card under this text
        others = plan["alternatives"] + 1 - len(plan["options"])
        if others > 0:
            parts.append(f"\nCòn {others}{'+' if plan['alternatives'] >= 50 or plan.get('truncated') else ''} tổ hợp khác; "
                         "muốn lớp cụ thể thì nhắn mã lớp.")
        if notes:
            parts.append("\nLưu ý:\n" + "\n".join("• " + note for note in notes))
        numbers = [str(number) for number in range(1, len(plan["options"]) + 1)]
        parts.append(f"\nBạn chọn phương án {', '.join(numbers[:-1])} hay {numbers[-1]}? "
                     "Nhắn ví dụ “phương án 2”. Chưa có gì được gửi lên cổng.")
        return "\n".join(parts)

    @staticmethod
    def selection_preview(selection, by_class, notes, cancel, term=None):
        rows = ["| Mã lớp | Mã học phần | Loại lớp | Lịch học | Số lượng ĐK | Ghi chú |", "|---|---|---|---|---|---|"]
        for entry in selection:
            row = by_class.get(entry["class_code"], {})
            schedule = timetable_card.schedule_text(row, by_class) or "—"
            seats = f"{row['registered']}/{row['capacity']}" if row.get("capacity") else "—"
            rows.append("| " + " | ".join(clean(value) for value in (
                entry["class_code"], entry.get("course_code") or "—", row.get("kind") or "—", schedule, seats, row.get("note") or "—")) + " |")
        where = f"trên cổng QLĐT, kỳ {term}" if term else "trên cổng QLĐT"
        heading = f"Các lớp sẽ hủy {where}:" if cancel else f"Các lớp sẽ đăng ký {where} (lớp TN trước):"
        parts = [heading, *rows]
        if notes:
            parts.append("\nLưu ý:\n" + "\n".join("• " + note for note in notes))
        action = "đánh dấu hủy các lớp này ở Bước 2" if cancel else "tích các lớp này ở Bước 1 rồi mở hộp xác nhận ở Bước 2"
        parts.append(f"\nNhắn 'chốt' để mình mở cổng QLĐT trong cửa sổ trình duyệt và {action}. Bạn chỉ cần đăng nhập (nếu cổng hỏi) "
                     "và tích reCAPTCHA ở bước cuối; mình không tự vượt reCAPTCHA.")
        return "\n".join(parts)
