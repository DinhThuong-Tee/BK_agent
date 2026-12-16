"""Isolated quality checks for personal calendar drafts and recurring events."""
from contextlib import ExitStack
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException

from app import chat_store
from app.core.tasks import intents as task_intents
from app.skill_runtime.personal_calendar import telegram_calendar
from mcp_servers.services.study_profile import private_graph
from mcp_servers.services.study_profile import schedule_times
from app.core.tasks.task_agent import TaskAgent
from app.schemas import ChatRequest
from app.core.tasks.intent_schema import Intent


NOW = datetime(2026, 10, 26, 9, 0, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))


@pytest.fixture
def calendar():
    with TemporaryDirectory() as folder, ExitStack() as stack:
        root = Path(folder)
        stack.enter_context(patch.object(chat_store, 'DB_PATH', root / 'chat.db'))
        stack.enter_context(patch.object(private_graph, 'DB_PATH', root / 'graph.db'))
        stack.enter_context(patch.object(telegram_calendar, 'DB_PATH', root / 'telegram.db'))
        stack.enter_context(patch.object(telegram_calendar, 'is_connected', return_value=True))
        stack.enter_context(patch.object(telegram_calendar, 'api', side_effect=AssertionError('network is forbidden')))
        stack.enter_context(patch('app.core.tasks.task_agent.now_local', return_value=NOW))
        stack.enter_context(patch('app.core.tasks.task_agent.DEFAULT_CALENDAR_PROVIDER', 'telegram'))
        session = uuid4()
        agent = TaskAgent()

        def ask(intent, message='Lịch cá nhân'):
            pending = chat_store.get_state(str(session)).get('pending')
            with patch.object(task_intents, 'extract', return_value=Intent.model_validate(intent)):
                return agent.handle(ChatRequest(question=message, session_id=session, request_id=uuid4(),
                                                draft_id=pending['id'] if pending and intent.get('action') in {'confirm', 'cancel'} else None))

        yield ask


def test_preview_explains_default_30_minutes_and_does_not_save(calendar):
    result = calendar({'action': 'calendar_add', 'events': [{'title': 'Họp', 'day': '2026-10-27', 'start': '10:30'}]})
    assert result.task_status == 'awaiting_confirmation'
    assert '10:30' in result.answer
    assert 'mặc định 30 phút' in result.answer
    assert telegram_calendar.all_events() == []


@pytest.mark.parametrize(('event', 'required', 'not_required'), [
    ({'title': 'Họp', 'start': '10:30'}, 'ngày', 'giờ bắt đầu'),
    ({'title': 'Họp', 'day': '2026-10-27'}, 'giờ bắt đầu', 'ngày cụ thể'),
    ({'day': '2026-10-27', 'start': '10:30'}, 'nội dung công việc', 'giờ bắt đầu'),
])
def test_missing_fields_only_ask_for_missing_data(calendar, event, required, not_required):
    result = calendar({'action': 'calendar_add', 'events': [event]})
    assert result.task_status == 'needs_information'
    assert required in result.answer
    assert not_required not in result.answer
    assert result.answer.count('?') <= 1
    assert telegram_calendar.all_events() == []


def test_multiple_missing_fields_are_one_request(calendar):
    result = calendar({'action': 'calendar_add', 'events': [{'title': 'Họp'}]})
    assert result.task_status == 'needs_information'
    assert 'ngày' in result.answer and 'giờ bắt đầu' in result.answer
    assert result.answer.count('?') <= 1


def test_edit_keeps_original_id_and_waits_for_confirmation(calendar):
    first = {'title': 'Họp', 'day': '2026-10-27', 'start': '10:30'}
    assert calendar({'action': 'calendar_add', 'events': [first]}).task_status == 'awaiting_confirmation'
    assert calendar({'action': 'confirm'}, 'Chốt lịch').task_status == 'done'
    old = telegram_calendar.all_events()[0]
    edit = {'action': 'calendar_update', 'target_event_id': old['id'], 'events': [{**first, 'start': '11:30'}]}
    assert calendar(edit, 'Chuyển lịch họp sang 11h30').task_status == 'awaiting_confirmation'
    assert telegram_calendar.all_events()[0]['start'] == '10:30:00'
    assert calendar({'action': 'confirm'}, 'Chốt lịch').task_status == 'done'
    assert len(telegram_calendar.all_events()) == 1
    assert telegram_calendar.all_events()[0]['id'] == old['id']
    assert telegram_calendar.all_events()[0]['start'] == '11:30:00'


def test_delete_by_list_index_only_removes_selected_occurrence(calendar):
    event = {'id': str(uuid4()), 'title': 'Họp', 'day': '2026-10-26', 'start': '10:00:00',
             'end': '10:30:00', 'reminder_minutes': 15, 'recurrence': ['RRULE:FREQ=WEEKLY;BYDAY=MO']}
    telegram_calendar.save_events([event])
    listing = calendar({'action': 'calendar_list', 'from_day': '2026-10-26', 'to_day': '2026-11-02'}, 'Đọc lịch')
    assert '2026-10-26' in listing.answer and '2026-11-02' in listing.answer
    result = calendar({'action': 'calendar_delete', 'target_index': 1}, 'Xóa số 1')
    assert result.task_status == 'awaiting_confirmation'
    assert '10:00–26/10/2026 10:30' in result.answer
    assert 'trước 15 phút' in result.answer and 'chỉ lần này' in result.answer
    assert len(telegram_calendar.read_calendar(NOW, NOW + timedelta(days=8))) == 2
    assert calendar({'action': 'confirm'}, 'Chốt').task_status == 'done'
    remaining = telegram_calendar.read_calendar(NOW, NOW + timedelta(days=8))
    assert len(remaining) == 1 and remaining[0]['start']['dateTime'].startswith('2026-11-02')


def test_cancel_delete_preview_keeps_event_and_reminder(calendar):
    event = {'id': str(uuid4()), 'title': 'Họp', 'day': '2026-10-27', 'start': '10:00:00',
             'end': '10:30:00', 'reminder_minutes': 15}
    telegram_calendar.save_events([event])
    result = calendar({'action': 'calendar_delete', 'query': 'Họp'}, 'Xóa lịch họp')
    assert result.task_status == 'awaiting_confirmation'
    assert len(telegram_calendar.all_events()) == 1
    assert calendar({'action': 'cancel'}, 'Hủy').task_status == 'done'
    assert telegram_calendar.all_events()[0]['id'] == event['id']


def test_stale_occurrence_snapshot_does_not_claim_to_delete_changed_occurrence(calendar):
    event = {'id': str(uuid4()), 'title': 'Họp', 'day': '2026-10-26', 'start': '10:00:00',
             'end': '10:30:00', 'reminder_minutes': 15, 'recurrence': ['RRULE:FREQ=WEEKLY;BYDAY=MO']}
    telegram_calendar.save_events([event])
    snapshot = telegram_calendar.read_calendar(NOW, NOW + timedelta(days=1))[0]
    telegram_calendar.save_events([{**event, 'start': '11:00:00', 'end': '11:30:00'}], update=True)
    with pytest.raises(HTTPException) as error:
        telegram_calendar.delete_events([snapshot])
    assert error.value.status_code == 409
    stored = telegram_calendar.all_events()[0]
    assert stored['start'] == '11:00:00'
    assert 'excluded_starts' not in stored


def test_deleting_stale_listed_occurrence_reports_read_again(calendar):
    event = {'id': str(uuid4()), 'title': 'Họp', 'day': '2026-10-26', 'start': '10:00:00',
             'end': '10:30:00', 'reminder_minutes': 15, 'recurrence': ['RRULE:FREQ=WEEKLY;BYDAY=MO']}
    telegram_calendar.save_events([event])
    assert '10:00' in calendar({'action': 'calendar_list'}, 'Đọc lịch').answer
    preview = calendar({'action': 'calendar_delete', 'target_index': 1}, 'Xóa số 1')
    assert preview.task_status == 'awaiting_confirmation'
    telegram_calendar.save_events([{**event, 'start': '11:00:00', 'end': '11:30:00'}], update=True)
    result = calendar({'action': 'confirm'}, 'Chốt')
    assert result.task_status == 'waiting'
    assert 'đọc lại' in result.answer.lower()
    assert 'đã xóa' not in result.answer.lower()
    assert 'excluded_starts' not in telegram_calendar.all_events()[0]


def test_recurring_occurrence_overlaps_window_from_previous_day():
    event = {'day': '2026-10-26', 'start': '23:45:00', 'end': '00:15:00', 'end_day': '2026-10-27',
             'recurrence': ['RRULE:FREQ=WEEKLY;BYDAY=MO']}
    begin = datetime(2026, 10, 27, 0, 0, tzinfo=NOW.tzinfo)
    finish = datetime(2026, 10, 27, 0, 10, tzinfo=NOW.tzinfo)
    result = schedule_times.occurrences(event, begin, finish)
    assert len(result) == 1 and result[0][0].day == 26


def test_recurring_occurrence_ending_before_window_is_excluded():
    event = {'day': '2026-10-26', 'start': '08:00:00', 'end': '08:30:00',
             'recurrence': ['RRULE:FREQ=WEEKLY;BYDAY=MO']}
    assert schedule_times.occurrences(event, NOW, NOW + timedelta(hours=1)) == []


def test_recurring_occurrence_ending_at_window_start_is_excluded():
    event = {'day': '2026-10-26', 'start': '08:30:00', 'end': '09:00:00',
             'recurrence': ['RRULE:FREQ=WEEKLY;BYDAY=MO']}
    assert schedule_times.occurrences(event, NOW, NOW + timedelta(hours=1)) == []


def test_recurring_occurrence_starting_at_window_end_is_excluded():
    event = {'day': '2026-10-26', 'start': '10:00:00', 'end': '10:30:00',
             'recurrence': ['RRULE:FREQ=WEEKLY;BYDAY=MO']}
    assert schedule_times.occurrences(event, NOW, NOW + timedelta(hours=1)) == []
