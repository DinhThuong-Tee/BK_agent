"""The calendar preview table (T-CAL-12/13): rows by day and time, the weekday next to the date, saved rows marked,
and other tables unchanged. No model, no stores: the saved schedule is given by hand."""
from app.core.tasks.helpers import schedule_table
from app.skill_runtime.personal_calendar import task_calendar
from app.skill_runtime.personal_calendar.calendar_preview import preview_rows
from app.skill_runtime.personal_calendar.task_calendar import CalendarTaskMixin


def event(event_id, title, day, start, **extra):
    end = f"{int(start[:2]) + 1:02d}{start[2:]}"
    return {"id": event_id, "title": title, "day": day, "start": start, "end": end, "reminder_minutes": 15, **extra}


SAVED = [event("s1", "Học nhóm", "2026-11-30", "14:00:00"), event("s2", "Khám răng", "2026-11-30", "08:00:00")]


def test_rows_are_sorted_and_saved_ones_are_marked():
    rows, hidden = preview_rows(SAVED, [event("n1", "Nộp bài", "2026-11-30", "10:30:00")])
    assert hidden == 0
    assert [(row["title"], row.get("saved", False)) for row in rows] == [
        ("Khám răng", True), ("Nộp bài", False), ("Học nhóm", True)]
    assert "saved" not in SAVED[0] and "preview" not in SAVED[0]  # the stored events are not changed


def test_the_preview_names_the_weekday_and_the_saved_rows(monkeypatch):
    monkeypatch.setattr(task_calendar.private_graph, "schedule", lambda: SAVED)
    lines = CalendarTaskMixin().preview_table([event("n1", "Nộp bài", "2026-11-30", "10:30:00")]).splitlines()
    assert lines[2].startswith("| Khám răng (đã lưu) | 2026-11-30 (T2) | 08:00–09:00 |")
    assert lines[3].startswith("| Nộp bài | 2026-11-30 (T2) | 10:30–11:30 |")
    assert lines[4].startswith("| Học nhóm (đã lưu) |")


def test_other_tables_are_unchanged():
    line = schedule_table([event("x", "Nộp bài", "2026-11-30", "10:30:00")]).splitlines()[2]
    assert line.startswith("| Nộp bài | 2026-11-30 | 10:30–11:30 |")
