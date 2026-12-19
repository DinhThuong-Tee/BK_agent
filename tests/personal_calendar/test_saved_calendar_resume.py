"""A saved calendar event must not remain an expiring executable draft, nor be written again by «tiếp tục»."""
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

from app import chat_store
from app.core.tasks import intents as task_intents
from app.core.tasks.intent_schema import Intent
from app.core.tasks.task_agent import TaskAgent
from app.schemas import ChatRequest
from app.skill_runtime.connections import google_calendar
from app.skill_runtime.personal_calendar import calendar_store
from mcp_servers.services.study_profile import private_graph


def test_resume_after_the_draft_lifetime_does_not_repeat_the_write(tmp_path):
    now = [datetime(2026, 11, 3, 10, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))]
    session, writes = uuid4(), []
    config = SimpleNamespace(intent_api_key=None, intent_local_fast_path=True)
    with patch.object(chat_store, 'DB_PATH', tmp_path / 'chat.db'), \
         patch.object(chat_store, 'postgres_url', return_value=''), \
         patch.object(private_graph, 'schedule', return_value=[]), \
         patch.object(private_graph, 'detect_schedule_conflict', return_value=[]), \
         patch.object(google_calendar, 'has_session', return_value=False), \
         patch.object(calendar_store, 'save_events', side_effect=lambda events, update=False: writes.append(events)), \
         patch.object(task_intents, 'settings', config), \
         patch('app.core.tasks.task_agent.now_local', side_effect=lambda: now[0]):
        agent = TaskAgent()
        request = lambda text, **kw: ChatRequest(question=text, session_id=session, request_id=uuid4(), **kw)
        intent = Intent(action='calendar_add', events=[{'title': 'Họp', 'day': '2026-11-04', 'start': '14:00'}])
        with patch.object(task_intents, 'extract', return_value=intent):
            preview = agent.handle(request('Tạo lịch họp'))
        assert preview.task_status == 'awaiting_confirmation'
        state = chat_store.get_state(str(session))
        draft_id = state['pending']['id']
        state['agent_run'] = {'status': 'drafted', 'pending_id': draft_id}
        chat_store.put_state(str(session), state)
        assert agent.handle(request('ok', draft_id=draft_id)).task_status == 'done'
        assert len(writes) == 1
        state = chat_store.get_state(str(session))
        assert state['agent_run']['status'] == 'completed' and state['pending'] is None
        now[0] += timedelta(minutes=16)
        TaskAgent().handle(request('tiếp tục'))  # the state is read back from durable storage
        assert len(writes) == 1
        assert chat_store.get_state(str(session))['pending'] is None
