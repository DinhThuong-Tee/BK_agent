"""Check multi-turn AM/PM clarification without network or user data."""
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from app import chat_store
from app.core.tasks import intents as task_intents
from app.skill_runtime.personal_calendar import telegram_calendar
from mcp_servers.services.study_profile import private_graph
from app.core.tasks.task_agent import TaskAgent
from app.schemas import ChatRequest


@pytest.fixture
def conversation():
    now = datetime(2026, 10, 26, 9, 0, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))
    with TemporaryDirectory() as directory, ExitStack() as stack:
        root = Path(directory)
        for module in (chat_store, private_graph, telegram_calendar):
            stack.enter_context(patch.object(module, 'DB_PATH', root / (module.__name__.split('.')[-1] + '.db')))
        stack.enter_context(patch('app.core.tasks.task_agent.now_local', return_value=now))
        stack.enter_context(patch.object(task_intents, 'settings', Mock(intent_api_key=None, intent_local_fast_path=True)))
        stack.enter_context(patch.object(telegram_calendar, 'is_connected', return_value=True))
        stack.enter_context(patch.object(telegram_calendar, 'api', side_effect=AssertionError('Network forbidden')))
        session = uuid4()
        agent = TaskAgent()

        def say(message):
            return agent.handle(ChatRequest(question=message, session_id=session, request_id=uuid4()))

        yield say


def test_ambiguous_time_without_title_keeps_day_and_asks_for_title(conversation):
    first = conversation('Tạo lịch ngày mai 8h')
    assert first.task_status == 'needs_information'
    assert first.answer.count('?') <= 1
    second = conversation('Buổi sáng')
    assert second.task_status == 'needs_information'
    assert 'nội dung' in second.answer.lower()
    assert 'ngày' not in second.answer.lower()
    assert 'giờ bắt đầu' not in second.answer.lower()
    assert second.answer.count('?') <= 1
    assert telegram_calendar.all_events() == []


def test_ambiguous_time_range_preserves_start_end_and_title(conversation):
    first = conversation('Tạo lịch 8h đến 9h ngày mai họp')
    assert first.task_status == 'needs_information'
    assert first.answer.count('?') <= 1
    second = conversation('Buổi sáng')
    assert second.task_status == 'awaiting_confirmation'
    assert '08:00–09:00' in second.answer
    assert '2026-10-27' in second.answer
    assert 'họp' in second.answer.lower()
    assert telegram_calendar.all_events() == []
