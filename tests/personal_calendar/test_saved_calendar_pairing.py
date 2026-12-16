"""A saved calendar event must not remain an expiring executable draft."""
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from app import chat_store
from app.core.tasks import intents as task_intents
from app.skill_runtime.personal_calendar import telegram_calendar, telegram_routes
from mcp_servers.services.study_profile import private_graph
from app.core.tasks.task_agent import TaskAgent
from app.schemas import ChatRequest
from app.core.tasks.intent_schema import Intent


@pytest.mark.parametrize('method', ['pair_in_chat', 'resume_after_external_pair'])
def test_saved_event_pairing_after_draft_lifetime_does_not_repeat_write(tmp_path, method):
    now = [datetime(2026, 11, 3, 10, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))]
    session, writes, connected = uuid4(), [], [False]
    config = SimpleNamespace(intent_api_key=None, intent_local_fast_path=True)
    with patch.object(chat_store, 'DB_PATH', tmp_path / 'chat.db'), \
         patch.object(chat_store, 'postgres_url', return_value=''), \
         patch.object(private_graph, 'schedule', return_value=[]), \
         patch.object(private_graph, 'detect_schedule_conflict', return_value=[]), \
         patch.object(telegram_calendar, 'is_connected', side_effect=lambda: connected[0]), \
         patch.object(telegram_calendar, 'save_events', side_effect=lambda events, update=False: writes.append(events)), \
         patch.object(task_intents, 'settings', config), \
         patch('app.core.tasks.task_agent.now_local', side_effect=lambda: now[0]):
        agent = TaskAgent()
        request = lambda text, **kw: ChatRequest(question=text, session_id=session, request_id=uuid4(), **kw)
        intent = Intent(action='calendar_add', events=[{'title': 'Họp', 'day': '2026-11-04', 'start': '14:00'}])
        with patch.object(task_intents, 'extract', return_value=intent):
            preview = agent.handle(request('Tạo lịch họp'))
        assert preview.task_status == 'awaiting_confirmation'
        draft_id = chat_store.get_state(str(session))['pending']['id']
        state = chat_store.get_state(str(session))
        state['agent_run'] = {'status': 'drafted', 'pending_id': draft_id}
        chat_store.put_state(str(session), state)
        assert agent.handle(request('ok', draft_id=draft_id)).task_status == 'setup_required'
        assert len(writes) == 1
        assert chat_store.get_state(str(session))['agent_run']['status'] == 'completed'
        now[0] += timedelta(minutes=16)
        agent = TaskAgent()  # the state is read back from durable storage
        if method == 'pair_in_chat':
            with patch.object(telegram_routes, 'pair_user', return_value={'connected': True}):
                result = agent.handle(request('ID: 1234'))
        else:
            connected[0] = True
            result = agent.handle(request('tiếp tục'))
        assert result.task_status == 'done'
        assert len(writes) == 1
        assert chat_store.get_state(str(session))['pending'] is None
