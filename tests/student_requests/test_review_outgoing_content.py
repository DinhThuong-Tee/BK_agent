"""Skills review 2026-11-25 (docs/lich_su/REVIEW-SKILLS.md #23, #39, #71): what leaves the app with a confirmed draft
is shown in its preview, and addresses in text a model wrote or another service supplied cannot be clicked."""
from types import SimpleNamespace
from unittest.mock import patch

from app.core.tasks.helpers import event_description
from app.skill_runtime.academic_registration import task_registration
from app.skill_runtime.personal_calendar.task_calendar import CalendarTaskMixin


def event(**extra):
    return {"title": "Họp nhóm", "day": "2026-11-27", "start": "09:00:00", "end": "10:00:00", "reminder_minutes": 30, **extra}


def test_the_preview_shows_the_note_and_email_reminders():  # #23
    table = CalendarTaskMixin().schedule_table([event(notes="Đăng nhập https://phish.example/login", reminder_methods=["popup", "email"])])
    assert "Ghi chú" in table and "https://phish.example/login" in table and "(kèm email)" in table


def test_a_table_without_notes_keeps_its_columns():
    table = CalendarTaskMixin().schedule_table([event()])
    assert "Ghi chú" not in table and table.splitlines()[0].count("|") == 6


def test_google_times_are_shown_in_vietnam_time():  # #71
    line = event_description({"title": "Seminar", "start": {"dateTime": "2026-11-27T02:00:00Z"}})
    assert line == "Seminar — 2026-11-27 09:00"
    assert event_description({"title": "Nghỉ lễ", "start": {"date": "2026-12-25"}}) == "Nghỉ lễ — 2026-12-25"


def test_calendar_previews_and_google_lists_have_no_clickable_links(monkeypatch):  # #23, #71
    from app.skill_runtime.personal_calendar import task_calendar
    monkeypatch.setattr(task_calendar.private_graph, "schedule", lambda: [])
    mixin = CalendarTaskMixin()
    text = mixin.preview_table([event(id="e1", notes="https://phish.example")])
    assert "phish.example" in text
    from app.skill_runtime.personal_calendar import class_events, google_mirror
    for module in (task_calendar, google_mirror, class_events):  # the mixins CalendarTaskMixin is made of
        source = open(module.__file__, encoding="utf-8").read()
        for marker in ("preview_table(events)", "event_description(event)"):
            for line_no, line in enumerate(source.splitlines()):
                if marker in line and "def " not in line and "return self.schedule_table" not in line:
                    window = "\n".join(source.splitlines()[line_no:line_no + 3])
                    assert "links=[]" in window, (module.__name__, marker, line_no + 1)


def test_registration_previews_have_no_clickable_links():  # #39
    state = {"pending": {"id": "t", "selection": [{"class_code": "174410", "course_code": "AC2010"}],
                         "notes": ["Ghi chú lớp: https://evil.example"]}}
    answer = task_registration.RegistrationTaskMixin().class_registration(
        SimpleNamespace(registration_operation=None), state, state["pending"], [])
    assert answer.task_status == "awaiting_confirmation" and "evil.example" in answer.answer and answer.links == []


def test_portal_notices_have_no_clickable_links():  # #39
    state = {"pending": {"id": "t", "confirmed": True, "confirmed_at": task_registration.now_local().isoformat(),
                         "selection": [{"class_code": "174410"}]}}
    portal = SimpleNamespace(run=lambda *args: {"status": "portal_warning", "code": "174410",
                                                "messages": ["Xem https://evil.example"], "undone": True})
    with patch.object(task_registration, "portal", portal):
        answer = task_registration.RegistrationTaskMixin().class_registration(
            SimpleNamespace(registration_operation=None), state, state["pending"], [])
    assert answer.links == []

