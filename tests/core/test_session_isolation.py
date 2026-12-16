"""Session-key isolation; not an authentication test."""
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

from app import chat_store
from app.core.tasks import intents as task_intents
from app.skill_runtime.personal_calendar import telegram_calendar
from app.core.tasks.task_agent import TaskAgent
from app.schemas import ChatRequest


def test_attachment_requires_matching_session(tmp_path):
    with patch.object(chat_store, 'DB_PATH', tmp_path / 'chat.db'), \
         patch.object(chat_store, 'postgres_url', return_value=''), \
         patch.object(chat_store.time, 'time', return_value=1000):
        chat_store.put_attachment('session-a', 'attachment', 'private test text')
        assert chat_store.attachment_text('session-a', 'attachment') == 'private test text'
        assert chat_store.attachment_text('session-b', 'attachment') is None


def test_other_sessions_draft_id_cannot_confirm_own_or_other_draft(tmp_path):
    now = datetime(2026, 11, 3, 10, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))
    a, b = str(uuid4()), str(uuid4())
    pending_a = {'id': str(uuid4()), 'intent': {'action': 'calendar_add'},
                 'awaiting_confirmation': True, 'expires_at': (now + timedelta(minutes=15)).isoformat()}
    pending_b = {'id': str(uuid4()), 'intent': {'action': 'calendar_add'},
                 'awaiting_confirmation': True, 'expires_at': (now + timedelta(minutes=15)).isoformat()}
    with patch.object(chat_store, 'DB_PATH', tmp_path / 'chat.db'), \
         patch.object(chat_store, 'postgres_url', return_value=''), \
         patch.object(task_intents, 'settings', SimpleNamespace(intent_api_key=None, intent_local_fast_path=True)), \
         patch('app.core.tasks.task_agent.now_local', return_value=now), \
         patch.object(telegram_calendar, 'save_events') as save:
        chat_store.put_state(a, {'pending': pending_a, 'history': [], 'listed': []})
        chat_store.put_state(b, {'pending': pending_b, 'history': [], 'listed': []})
        result = TaskAgent().handle(ChatRequest(question='ok', session_id=a, request_id=uuid4(), draft_id=pending_b['id']))
        assert result.task_status == 'needs_information'
        assert chat_store.get_state(a)['pending'] == pending_a
        assert chat_store.get_state(b)['pending'] == pending_b
        save.assert_not_called()
