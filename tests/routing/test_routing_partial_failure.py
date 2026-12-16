"""A side effect with an unknown outcome must never be repeated automatically."""
from datetime import datetime
import hashlib
import json
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException

from app import chat_store
from app.core.tasks import intents as task_intents
from app.skill_runtime.personal_calendar import telegram_calendar
from mcp_servers.services.study_profile import private_graph
from app.core.tasks.task_agent import TaskAgent
from app.schemas import ChatRequest
from app.core.tasks.intent_schema import Intent


@pytest.mark.parametrize('error', [RuntimeError('simulated lost response'), HTTPException(503, 'unavailable')])
def test_unknown_write_outcome_is_not_replayed_by_resume(tmp_path, error):
    now = datetime(2026, 11, 3, 10, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))
    session, writes = uuid4(), []
    config = SimpleNamespace(intent_api_key=None, intent_local_fast_path=True)
    with patch.object(chat_store, 'DB_PATH', tmp_path / 'chat.db'), \
         patch.object(chat_store, 'postgres_url', return_value=''), \
         patch.object(private_graph, 'schedule', return_value=[]), \
         patch.object(private_graph, 'detect_schedule_conflict', return_value=[]), \
         patch.object(telegram_calendar, 'is_connected', return_value=True), \
         patch.object(task_intents, 'settings', config), \
         patch('app.core.tasks.task_agent.now_local', return_value=now):
        agent = TaskAgent()
        intent = Intent(action='calendar_add', events=[{'title': 'Họp', 'day': '2026-11-04', 'start': '14:00'}])
        with patch.object(task_intents, 'extract', return_value=intent):
            preview = agent.handle(ChatRequest(question='Tạo lịch họp', session_id=session, request_id=uuid4()))
        assert preview.task_status == 'awaiting_confirmation'
        draft_id = chat_store.get_state(str(session))['pending']['id']

        def write_then_fail(*args, **kwargs):
            writes.append('possibly committed')
            raise error

        with patch.object(telegram_calendar, 'save_events', side_effect=write_then_fail):
            first = agent.handle(ChatRequest(question='ok', session_id=session, request_id=uuid4(), draft_id=draft_id))
            resumed = agent.handle(ChatRequest(question='tiếp tục', session_id=session, request_id=uuid4(), draft_id=draft_id))
        assert first.task_status == 'interrupted'
        assert resumed.task_status == 'interrupted'
        assert len(writes) == 1


@pytest.mark.parametrize('status', [401, 403, 409, 429, 503])
def test_server_error_does_not_expose_service_details(tmp_path, status):
    session = uuid4()
    now = datetime(2026, 11, 3, 10, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))
    with patch.object(chat_store, 'DB_PATH', tmp_path / 'chat.db'), \
         patch.object(chat_store, 'postgres_url', return_value=''), \
         patch.object(task_intents, 'extract', return_value=Intent(action='calendar_list')), \
         patch('app.core.tasks.task_agent.now_local', return_value=now):
        agent = TaskAgent()
        with patch.object(agent, 'calendar', side_effect=HTTPException(status, 'token=test-secret /private/path')):
            response = agent.handle(ChatRequest(question='Đọc lịch', session_id=session, request_id=uuid4()))
    assert 'test-secret' not in response.answer
    assert '/private/path' not in response.answer


def test_crashed_confirm_is_not_resumed_as_authorized_write(tmp_path):
    now = datetime(2026, 11, 3, 10, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))
    session, draft_id, request_id = uuid4(), uuid4(), uuid4()
    pending = {'id': str(draft_id), 'intent': {'action': 'calendar_add', 'events': [
        {'title': 'Họp', 'day': '2026-11-04', 'start': '14:00'}]},
        'awaiting_confirmation': True, 'confirmed': True, 'execution_state': 'running',
        'expires_at': '2026-11-03T10:15:00+07:00'}
    with patch.object(chat_store, 'DB_PATH', tmp_path / 'chat.db'), \
         patch.object(chat_store, 'postgres_url', return_value=''), \
         patch.object(task_intents, 'settings', SimpleNamespace(intent_api_key=None, intent_local_fast_path=True)), \
         patch('app.core.tasks.task_agent.now_local', return_value=now), \
         patch.object(telegram_calendar, 'save_events') as save:
        chat_store.put_state(str(session), {'pending': pending, 'history': [], 'listed': []})
        result = TaskAgent().handle(ChatRequest(question='tiếp tục', session_id=session, request_id=request_id, draft_id=draft_id))
        recovered = chat_store.get_state(str(session))
    assert result.task_status == 'interrupted'
    assert recovered['pending'] is None
    assert recovered['uncertain_task']['id'] == str(draft_id)
    assert recovered['uncertain_task']['execution_unknown'] is True
    assert not recovered['uncertain_task']['confirmed']
    save.assert_not_called()


def test_crashed_same_request_is_interrupted_not_reexecuted(tmp_path):
    now = datetime(2026, 11, 3, 10, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))
    session, draft_id, request_id = uuid4(), uuid4(), uuid4()
    pending = {'id': str(draft_id), 'intent': {'action': 'calendar_add'}, 'confirmed': True,
               'awaiting_confirmation': True, 'execution_state': 'running',
               'expires_at': '2026-11-03T10:15:00+07:00'}
    payload = {'question': 'ok', 'attachment': 'None', 'draft_id': str(draft_id)}
    fingerprint = hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()
    with patch.object(chat_store, 'DB_PATH', tmp_path / 'chat.db'), \
         patch.object(chat_store, 'postgres_url', return_value=''), \
         patch('app.core.tasks.task_agent.now_local', return_value=now), \
         patch.object(telegram_calendar, 'save_events') as save:
        chat_store.put_state(str(session), {'pending': pending, 'history': [], 'listed': []})
        assert chat_store.claim_receipt(str(session), str(request_id), fingerprint)[0]
        result = TaskAgent().handle(ChatRequest(question='ok', session_id=session, request_id=request_id, draft_id=draft_id))
        assert result.task_status == 'interrupted'
        assert chat_store.get_state(str(session))['uncertain_task']['id'] == str(draft_id)
        save.assert_not_called()
