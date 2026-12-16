"""Tests for explicit control messages; no service or user data is used."""
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo
import unicodedata

import pytest
from pydantic import ValidationError

from app import chat_store
from app.core.tasks import intents as task_intents
from app.core.tasks.task_agent import TaskAgent
from app.schemas import ChatRequest
from app.skill_runtime.student_qa.regulations.routing import QuestionRouter
from app.schemas import RetrievalMode
from app.core.tasks.intent_schema import Intent


@pytest.mark.parametrize(('message', 'action'), [
    ('đúng', 'confirm'), ('vâng', 'confirm'), ('thôi', 'cancel'),
    ('không', 'cancel'), ('thôi hủy', 'cancel'),
])
def test_unambiguous_control_words(message, action):
    config = SimpleNamespace(intent_api_key=None, intent_local_fast_path=True)
    now = datetime(2026, 11, 3, 10, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))
    with patch.object(task_intents, 'settings', config):
        assert task_intents.extract(message, {}, now).action == action


def test_model_cannot_confirm_when_message_also_requests_edit(tmp_path):
    session = str(uuid4())
    pending = {'id': str(uuid4()), 'awaiting_confirmation': True,
               'intent': {'action': 'calendar_add'}}
    with patch.object(chat_store, 'DB_PATH', tmp_path / 'chat.db'), \
         patch.object(chat_store, 'postgres_url', return_value=''), \
         patch.object(task_intents, 'extract', return_value=Intent(action='confirm')):
        chat_store.put_state(session, {'pending': pending, 'history': [], 'listed': []})
        agent = TaskAgent()
        with patch.object(agent, 'calendar', side_effect=AssertionError('must not execute')):
            result = agent.handle(ChatRequest(question='ok nhưng đổi giờ', session_id=session, request_id=uuid4()))
        assert result.task_status == 'needs_information'
        assert result.answer.count('?') == 1
        assert chat_store.get_state(session)['pending'] == pending


@pytest.mark.parametrize(('message', 'expected'), [
    ('đúng', 'confirm'), ('ĐÚNG', 'confirm'), ('dừng', 'cancel'),
    ('DỪNG', 'cancel'), ('dung', 'clarify'),
])
def test_stop_is_never_mistaken_for_affirmation(message, expected):
    config = SimpleNamespace(intent_api_key=None, intent_local_fast_path=True)
    now = datetime(2026, 11, 3, 10, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))
    with patch.object(task_intents, 'settings', config):
        assert task_intents.extract(message, {'pending': {'id': 'task'}}, now).action == expected


def test_mixed_acknowledgement_cannot_fall_through_to_advisory(tmp_path):
    session = str(uuid4())
    pending = {'id': str(uuid4()), 'awaiting_confirmation': True,
               'intent': {'action': 'calendar_add'}}
    with patch.object(chat_store, 'DB_PATH', tmp_path / 'chat.db'), \
         patch.object(chat_store, 'postgres_url', return_value=''), \
         patch.object(task_intents, 'extract', return_value=Intent(action='advisory', query='khác')):
        chat_store.put_state(session, {'pending': pending, 'history': [], 'listed': []})
        response = TaskAgent().handle(ChatRequest(question='ok nhưng đổi giờ', session_id=session, request_id=uuid4()))
        assert response is not None and response.task_status == 'needs_information'
        assert response.answer.count('?') == 1
        assert chat_store.get_state(session)['pending'] == pending


def test_model_cannot_cancel_draft_without_explicit_cancel(tmp_path):
    session = str(uuid4())
    pending = {'id': str(uuid4()), 'awaiting_confirmation': True,
               'intent': {'action': 'calendar_add'}}
    with patch.object(chat_store, 'DB_PATH', tmp_path / 'chat.db'), \
         patch.object(chat_store, 'postgres_url', return_value=''), \
         patch.object(task_intents, 'extract', return_value=Intent(action='cancel')):
        chat_store.put_state(session, {'pending': pending, 'history': [], 'listed': []})
        response = TaskAgent().handle(ChatRequest(question='Không chắc giờ này có phù hợp không', session_id=session,
                                                  request_id=uuid4(), draft_id=pending['id']))
        assert response.task_status == 'needs_information'
        assert response.answer.count('?') == 1
        assert chat_store.get_state(session)['pending'] == pending


def test_unicode_normalization_keeps_confirmation_and_stop_distinct():
    assert task_intents.explicit_control(unicodedata.normalize('NFD', 'ĐÚNG')) == 'confirm'
    assert task_intents.explicit_control(unicodedata.normalize('NFD', 'DỪNG')) == 'cancel'
    assert task_intents.explicit_control('dung') == 'ambiguous'
    assert task_intents.explicit_control('   ') is None


@pytest.mark.parametrize('text, expected', [
    # Plan item L2: punctuation and trailing politeness words around a control.
    ('Chốt.', 'confirm'), ('chốt nhé', 'confirm'), ('ok!', 'confirm'), ('Xác nhận ạ', 'confirm'),
    ('chốt luôn nha bạn', 'confirm'), ('đúng!', 'confirm'), ('hủy đi', 'cancel'), ('Dừng!', 'cancel'),
    ('thôi hủy nhé.', 'cancel'), ('dung nhe', 'ambiguous'),
    # A clear cancel in a few words, with or without the pause comma.
    ('Thôi, không làm nữa', 'cancel'), ('thôi không làm nữa ạ', 'cancel'), ('Không cần nữa.', 'cancel'),
    ('Thôi bỏ đi', 'cancel'), ('thôi khỏi nhé', 'cancel'),
    # "ok làm đi" is the spec's example of a confirm (skill_specs 7.6).
    ('ok làm đi', 'confirm'), ('Làm đi!', 'confirm'), ('ok làm luôn nhé', 'confirm'), ('ok chốt', 'confirm'),
    ('làm đi cho mình bài tập', None),
    # Still not a control: more than a control word plus fillers.
    ('chốt lịch thi giúp mình', None), ('ok nhưng đổi giờ', None), ('không chắc lắm', None),
    ('Chưa đâu, để mình suy nghĩ thêm', None), ('không làm nữa thì sao', None), ('thôi, đổi sang 9h', None),
    ('nhé', None), ('ạ', None), ('...', None),
])
def test_controls_ignore_punctuation_and_trailing_fillers(text, expected):
    assert task_intents.explicit_control(text) == expected


def test_request_rejects_empty_and_oversized_input():
    with pytest.raises(ValidationError):
        ChatRequest(question='')
    with pytest.raises(ValidationError):
        ChatRequest(question='x' * 30001)


@pytest.mark.parametrize('mode', [RetrievalMode.LINEAR, RetrievalMode.GRAPH, RetrievalMode.HYBRID])
def test_explicit_retrieval_mode_is_preserved(mode):
    assert QuestionRouter().plan('Điều kiện tốt nghiệp?', mode).mode is mode


@pytest.mark.parametrize('expires', ['2026-11-03T10:00:00+07:00', '2026-11-03T10:00:00', 'invalid', None])
def test_expired_or_invalid_draft_is_never_confirmed(expires):
    now = datetime(2026, 11, 3, 10, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))
    draft_id = str(uuid4())
    pending = {'id': draft_id, 'awaiting_confirmation': True, 'intent': {'action': 'calendar_add'}}
    if expires is not None:
        pending['expires_at'] = expires
    state = {'pending': pending}
    with patch('app.core.tasks.task_agent.now_local', return_value=now):
        response = TaskAgent().execute(Intent(action='confirm'), state, 'test', draft_id)
    assert response.task_status == 'needs_information'
    assert 'hết hạn' in response.answer.lower()
    assert state['pending'] is None
