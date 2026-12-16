"""Skills review 2026-11-25 on the personal calendar and connections (docs/REVIEW-SKILLS.md #24–#26, #70, #74, #75).
No Google and no Telegram: sessions and stores are fakes or temporary files."""
from datetime import date, datetime, time
from types import SimpleNamespace
from unittest.mock import patch

from app.core.tasks import intents as task_intents
from app.core.clock import LOCAL_TZ
from app.core.tasks.helpers import prepare_events
from app.core.tasks.intent_schema import EventDraft, Intent
from app.skill_runtime.connections import google_calendar
from app.skill_runtime.personal_calendar import agent_data
from mcp_servers.services.study_profile import private_graph
from mcp_servers.services.study_profile import schedule_times

NOW = datetime(2026, 11, 25, 12, 0, tzinfo=LOCAL_TZ)


def drafts(**fields):
    return Intent(action="calendar_add", events=[EventDraft(title="Ôn thi", day=date(2026, 11, 26), **fields)])


def test_an_end_before_the_start_ends_the_next_day():  # #25
    events, missing = prepare_events(drafts(start=time(23, 0), end=time(1, 0)), "00000000-0000-0000-0000-000000000001", NOW)
    assert missing == [] and events[0]["end_day"] == "2026-11-27" and events[0]["end"] == "01:00:00"


def test_a_duration_past_midnight_ends_the_next_day():  # #25
    events, missing = prepare_events(drafts(start=time(23, 0), duration_minutes=120), "00000000-0000-0000-0000-000000000001", NOW)
    assert missing == [] and events[0]["end_day"] == "2026-11-27" and events[0]["end"] == "01:00:00"


def test_a_rule_error_is_one_vietnamese_sentence_without_pydantic_text():  # #25
    events, missing = prepare_events(drafts(start=time(9, 0), end=time(9, 0)), "00000000-0000-0000-0000-000000000001", NOW)
    assert events == [] and len(missing) == 1
    assert "pydantic" not in missing[0] and "validation error" not in missing[0] and "Giờ kết thúc" in missing[0]


def broken():
    return {"id": "broken", "title": "Lịch hỏng", "day": "2026-11-26", "start": "xx", "end": "10:00:00"}


def test_one_broken_saved_event_no_longer_blocks_the_conflict_check(monkeypatch):  # #26
    monkeypatch.setattr(private_graph, "schedule", lambda: [broken()])
    new = {"id": "n1", "title": "Họp", "day": "2026-11-27", "start": "09:00:00", "end": "10:00:00"}
    check = private_graph.check_schedule_conflicts([new])
    assert check["missing"] == [] and check["status"] == "clear" and check["unreadable"] == ["Lịch hỏng"]
    assert "Lịch hỏng" in schedule_times.unreadable_note(check)


def test_reading_lists_skip_a_broken_event():  # #26
    begin, end = NOW, NOW.replace(day=30)
    assert schedule_times.readable_occurrences(broken(), begin, end) == []
    names = []
    schedule_times.readable_occurrences(broken(), begin, end, names)
    assert names == ["Lịch hỏng"]


def test_the_agent_ignores_all_day_and_free_google_events(monkeypatch, tmp_path):  # #70
    remote = [
        {"id": "a", "title": "Sinh nhật", "start": {"date": "2026-11-26"}, "end": {"date": "2026-11-27"}},
        {"id": "b", "title": "Rảnh", "transparency": "transparent",
         "start": {"dateTime": "2026-11-26T09:00:00+07:00"}, "end": {"dateTime": "2026-11-26T10:00:00+07:00"}},
        {"id": "c", "title": "Họp", "start": {"dateTime": "2026-11-26T14:00:00+07:00"}, "end": {"dateTime": "2026-11-26T15:00:00+07:00"}},
    ]
    monkeypatch.setattr(private_graph, "schedule", lambda: [])
    monkeypatch.setattr(agent_data.telegram_calendar, "all_events", lambda: [])
    monkeypatch.setattr(google_calendar, "read_calendar", lambda begin, end: remote)
    google_calendar.TOKEN_FILE.write_bytes(b"test-only")
    busy = agent_data.schedule_snapshot(SimpleNamespace(from_day=date(2026, 11, 26), to_day=date(2026, 11, 26), scope="all"))
    assert [item["id"] for item in busy] == ["c"]


def test_a_412_is_reported_as_changed_and_never_overwritten():  # #74
    calls = []

    class Response:
        def __init__(self, status, body=None):
            self.status_code, self.body = status, body or {}

        def json(self):
            return self.body

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(self.status_code)

    event_id = "00000000-0000-0000-0000-000000000001"
    remote = {"etag": "e2", "extendedProperties": {"private": {"student_rag_id": event_id}}}
    session = SimpleNamespace(get=lambda url, timeout: Response(200, remote),
                              patch=lambda url, json, headers, timeout: calls.append(headers) or Response(412))
    event = {"id": event_id, "title": "Họp", "day": "2026-11-27", "start": "09:00:00", "end": "10:00:00", "reminder_minutes": 30,
             "room": None, "category": "personal", "status": "confirmed"}
    assert google_calendar.publish_event(session, event) == "changed"
    assert calls == [{"If-Match": "e2"}]


def test_a_single_digit_while_waiting_for_telegram_is_not_an_id():  # #75
    state = {"awaiting_telegram_id": True}
    with patch.object(task_intents, "semantic_extract", return_value=Intent(action="clarify")):
        assert task_intents.extract("2", state, NOW).action != "telegram_pair"
        assert task_intents.extract("123456789", state, NOW).telegram_user_id == 123456789
        assert task_intents.extract("id 42", state, NOW).telegram_user_id == 42


def test_a_weekly_event_whose_first_day_passed_starts_at_its_next_session():  # #76
    intent = Intent(action="calendar_add", events=[EventDraft(title="Gym", day=date(2026, 11, 2), start=time(18, 0),
                                                               end=time(19, 0), weekdays=[0])])
    events, missing = prepare_events(intent, "00000000-0000-0000-0000-000000000001", NOW, reject_past=True)
    assert missing == [] and events[0]["day"] == "2026-11-30"  # NOW is Wednesday 25/11; the next Monday


def test_a_revoked_session_stops_the_batch_and_asks_to_reconnect(monkeypatch):  # #73
    from contextlib import contextmanager
    from google.auth.exceptions import RefreshError
    google_calendar.TOKEN_FILE.write_bytes(b"test-only")

    @contextmanager
    def session():
        yield object()
    calls = []

    def publish(session, event, **options):
        calls.append(event["id"])
        raise RefreshError("invalid_grant: Token has been expired or revoked.")
    monkeypatch.setattr(google_calendar, "google_session", session)
    monkeypatch.setattr(google_calendar, "publish_event", publish)
    events = [{"id": str(index), "title": f"Lịch {index}"} for index in range(3)]
    results = google_calendar.publish_chat_events(events)
    assert [item["status"] for item in results] == ["unauthorized"] * 3 and calls == ["0"]
    assert not google_calendar.TOKEN_FILE.exists()


def test_a_401_while_reading_asks_to_reconnect():  # #73
    import pytest
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as caught:
        google_calendar.check_read(SimpleNamespace(status_code=401))
    assert caught.value.status_code == 401


def test_a_google_copy_deleted_on_google_is_forgotten_when_the_range_is_read(monkeypatch):  # #27
    from app.skill_runtime.personal_calendar.task_calendar import CalendarTaskMixin
    kept = {"id": "keep", "title": "Còn", "day": "2026-11-26", "start": "09:00:00", "end": "10:00:00"}
    ghost = {"id": "ghost", "title": "Ma", "day": "2026-11-26", "start": "11:00:00", "end": "12:00:00"}
    later = {"id": "later", "title": "Ngoài khoảng", "day": "2026-12-20", "start": "11:00:00", "end": "12:00:00"}
    local = {"id": "local", "title": "Telegram", "day": "2026-11-26", "start": "13:00:00", "end": "14:00:00"}
    monkeypatch.setattr(private_graph, "schedule_sources", lambda: [(kept, "google-confirmed"), (ghost, "google-confirmed"),
                                                                    (later, "google-confirmed"), (local, "user-confirmed")])
    removed = []
    monkeypatch.setattr(private_graph, "remove_event", removed.append)
    gone = CalendarTaskMixin.forget_deleted_google_copies([{"id": "srkeep", "local_id": "keep"}],
                                                          NOW, NOW.replace(day=29))
    assert gone == ["Ma"] and removed == ["ghost"]
