"""Regression checks for the offline calendar fallback; no network or real data."""
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

from app import chat_store
from app.core.tasks import intents as task_intents
from app.core.tasks import calendar_rules
from app.skill_runtime.personal_calendar import telegram_calendar
from mcp_servers.services.study_profile import private_graph
from app.core.tasks.task_agent import TaskAgent
from app.schemas import ChatRequest


NOW = datetime(2026, 11, 3, 10, 0, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))


def test_missing_hour_retains_known_fields_and_does_not_save():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        session = uuid4()
        config = SimpleNamespace(intent_api_key=None, intent_local_fast_path=True)
        with patch.object(chat_store, 'DB_PATH', root / 'chat.db'), \
             patch.object(private_graph, 'DB_PATH', root / 'graph.db'), \
             patch.object(telegram_calendar, 'DB_PATH', root / 'calendar.db'), \
             patch.object(task_intents, 'settings', config), \
             patch.object(task_intents, 'semantic_extract', side_effect=AssertionError('network forbidden')), \
             patch.object(telegram_calendar, 'save_events') as save, \
             patch.object(telegram_calendar, 'api', side_effect=AssertionError('network forbidden')), \
             patch('app.core.tasks.task_agent.now_local', return_value=NOW):
            result = TaskAgent().handle(ChatRequest(
                question='Tạo lịch cá nhân gặp thầy ngày mai', session_id=session, request_id=uuid4()))
            state = chat_store.get_state(str(session))
        assert result.task_status == 'needs_information'
        assert 'giờ bắt đầu' in result.answer
        assert 'ngày cụ thể' not in result.answer
        assert result.answer.count('?') <= 1
        draft = state['pending']['intent']['events'][0]
        assert draft['title'] == 'gặp thầy'
        assert draft['day'] == '2026-11-04'
        assert draft['start'] is None
        save.assert_not_called()


def test_ambiguous_hour_asks_for_period_without_saving_wrong_event():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        session = uuid4()
        config = SimpleNamespace(intent_api_key=None, intent_local_fast_path=True)
        with patch.object(chat_store, 'DB_PATH', root / 'chat.db'), \
             patch.object(private_graph, 'DB_PATH', root / 'graph.db'), \
             patch.object(telegram_calendar, 'DB_PATH', root / 'calendar.db'), \
             patch.object(task_intents, 'settings', config), \
             patch.object(task_intents, 'semantic_extract', side_effect=AssertionError('network forbidden')), \
             patch.object(telegram_calendar, 'save_events') as save, \
             patch.object(telegram_calendar, 'api', side_effect=AssertionError('network forbidden')), \
             patch('app.core.tasks.task_agent.now_local', return_value=NOW):
            result = TaskAgent().handle(ChatRequest(
                question='Tạo lịch cá nhân họp ngày mai lúc 8h', session_id=session, request_id=uuid4()))
            pending = chat_store.get_state(str(session))['pending']
            assert pending['ambiguous_time'] == [8, 0]
            assert pending['intent']['events'][0]['start'] is None
            followup = TaskAgent().handle(ChatRequest(
                question='Buổi sáng', session_id=session, request_id=uuid4()))
            resolved = chat_store.get_state(str(session))['pending']
        assert result.task_status == 'needs_information'
        assert 'sáng' in result.answer and 'tối' in result.answer
        assert result.answer.count('?') == 1
        assert followup.task_status == 'awaiting_confirmation'
        assert resolved['intent']['events'][0]['title'] == 'họp'
        assert resolved['intent']['events'][0]['day'] == '2026-11-04'
        assert resolved['intent']['events'][0]['start'] == '08:00:00'
        assert 'ambiguous_time' not in resolved
        save.assert_not_called()


def test_period_followup_still_asks_for_missing_day_and_preserves_previous_task():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        session = uuid4()
        config = SimpleNamespace(intent_api_key=None, intent_local_fast_path=True)
        with patch.object(chat_store, 'DB_PATH', root / 'chat.db'), \
             patch.object(private_graph, 'DB_PATH', root / 'graph.db'), \
             patch.object(telegram_calendar, 'DB_PATH', root / 'calendar.db'), \
             patch.object(task_intents, 'settings', config), \
             patch.object(task_intents, 'semantic_extract', side_effect=AssertionError('network forbidden')), \
             patch.object(telegram_calendar, 'save_events') as save, \
             patch('app.core.tasks.task_agent.now_local', return_value=NOW):
            agent = TaskAgent()
            def ask(text):
                return agent.handle(ChatRequest(question=text, session_id=session, request_id=uuid4()))
            assert ask('Tạo lịch cá nhân làm báo cáo ngày mai lúc 14h').task_status == 'awaiting_confirmation'
            old = chat_store.get_state(str(session))['pending']
            assert ask('Tạo lịch cá nhân gặp thầy lúc 8h').task_status == 'needs_information'
            state = chat_store.get_state(str(session))
            assert any(item['id'] == old['id'] for item in state['task_archive'])
            reply = ask('Buổi sáng')
            pending = chat_store.get_state(str(session))['pending']
        assert reply.task_status == 'needs_information'
        assert 'ngày' in reply.answer and 'giờ bắt đầu' not in reply.answer
        assert reply.answer.count('?') <= 1
        assert pending['intent']['events'][0]['title'] == 'gặp thầy'
        assert pending['intent']['events'][0]['day'] is None
        assert pending['intent']['events'][0]['start'] == '08:00:00'
        save.assert_not_called()


def test_toi_pronoun_is_not_interpreted_as_evening():
    intent = calendar_rules.simple_calendar('Tạo lịch ngày mai 10h tôi đi họp', NOW)
    assert intent.events[0].start.isoformat() == '10:00:00'
    assert intent.events[0].title == 'tôi đi họp'
    evening = calendar_rules.simple_calendar('Tạo lịch ngày mai 10h tối đi họp', NOW)
    assert evening.events[0].start.isoformat() == '22:00:00'
    assert calendar_rules.simple_calendar('Tạo lịch ngày mai 10h toi đi họp', NOW) is None


def test_unsupported_recurrence_and_competing_days_are_not_discarded():
    for text in (
        'Tạo lịch sáng mai 08h đi làm mỗi buổi sáng',
        'Tạo lịch ngày mai 20h đi làm ngày kia',
        'Tạo lịch cá nhân tập thể dục mỗi ngày lúc 20h',
        'Tạo lịch cá nhân họp chiều mai lúc 8h',
    ):
        assert calendar_rules.simple_calendar(text, NOW) is None


def test_hour_minus_minutes_preserves_date_and_reminder():
    intent = calendar_rules.simple_calendar(
        'Tạo lịch cá nhân họp 10h kém 15 sáng mai, nhắc trước 5 phút', NOW)
    event = intent.events[0]
    assert event.day.isoformat() == '2026-11-04'
    assert event.start.isoformat() == '09:45:00'
    assert event.reminder_minutes == 5
    midnight = calendar_rules.simple_calendar('Tạo lịch cá nhân họp ngày mai lúc 1h kém 15 sáng', NOW)
    assert midnight.events[0].start.isoformat() == '00:45:00'
    assert calendar_rules.simple_calendar('Tạo lịch cá nhân họp 12h kém 15 sáng mai', NOW) is None
    assert calendar_rules.simple_calendar('Tạo lịch cá nhân họp 0h kém 15 sáng mai', NOW) is None
    assert calendar_rules.simple_calendar('Tạo lịch cá nhân họp ngày mai 10h kém 15 tôi đi làm', NOW) is None
