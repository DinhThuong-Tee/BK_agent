"""Routing precedence checks with all external services replaced by mocks."""
from unittest.mock import patch
from uuid import uuid4
from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock

import pytest

from app.core.chat import api as chat_api
from app.core.tasks import intents as task_intents
from app.schemas import ChatRequest
from app.core.tasks.helpers import reply


@pytest.fixture(autouse=True)
def isolated_chat_store(tmp_path, monkeypatch):
    monkeypatch.setattr(chat_api.chat_store, 'DB_PATH', tmp_path / 'chat.db')
    monkeypatch.setattr(chat_api.chat_store, 'postgres_url', lambda: '')


def test_hoi_wins_inside_project():
    request = ChatRequest(question='/hoi điều kiện tốt nghiệp', project_id=uuid4(),
                          session_id=uuid4(), request_id=uuid4())
    answered = reply('quy chế')
    answered.retrieval.linear = True
    with patch.object(chat_api, 'require_local_json'), \
         patch.object(chat_api.project_advisor, 'answer') as advisor, \
         patch.object(chat_api.service, 'answer', return_value=answered) as answer, \
         patch.object(chat_api.agent, 'remember_advisory'):
        response = chat_api.chat(request, None)
    assert response.answer == 'quy chế'
    answer.assert_called_once()
    assert answer.call_args.args[0] == 'điều kiện tốt nghiệp'
    advisor.assert_not_called()


def test_slash_skill_inside_project_is_plain_text_for_the_project_advisor():
    # «/skill <id>» is no longer a command (owner, 2026-12-11): in a project it is a question like any other.
    request = ChatRequest(question='/skill study-plan ôn thi', project_id=uuid4(),
                          session_id=uuid4(), request_id=uuid4())
    with patch.object(chat_api, 'require_local_json'), \
         patch.object(chat_api.project_store, 'bind_session') as bind, \
         patch.object(chat_api.project_advisor, 'answer', return_value=reply('dự án')) as advisor, \
         patch.object(chat_api.agent, 'remember_advisory'):
        response = chat_api.chat(request, None)
    assert response.answer == 'dự án'
    bind.assert_called_once()
    assert advisor.call_args.args[1] == '/skill study-plan ôn thi'


def test_explicit_confirmation_wins_inside_project():
    request = ChatRequest(question='ok', project_id=uuid4(), session_id=uuid4(),
                          request_id=uuid4(), draft_id=uuid4())
    waiting = {'pending': {'id': str(request.draft_id), 'intent': {'action': 'calendar_add'}}}
    with patch.object(chat_api, 'require_local_json'), \
         patch.object(chat_api.chat_store, 'get_state', return_value=waiting), \
         patch.object(chat_api.project_store, 'bind_session') as bind, \
         patch.object(chat_api.project_advisor, 'answer') as advisor, \
         patch.object(chat_api.chat_store, 'receipt', return_value=None), \
         patch.object(chat_api.agent, 'remember_advisory'), \
         patch.object(chat_api.agent, 'handle', return_value=reply('xác nhận', 'needs_information')) as agent:
        response = chat_api.chat(request, None)
    assert response.answer == 'xác nhận'
    bind.assert_called_once()
    agent.assert_called_once()
    advisor.assert_not_called()


def test_pending_task_is_considered_before_manager_or_form():
    request = ChatRequest(question='đổi sang 9h', session_id=uuid4(), request_id=uuid4())
    pending = {'id': str(uuid4()), 'intent': {'action': 'calendar_add'}}
    with patch.object(chat_api, 'require_local_json'), \
         patch.object(chat_api.project_store, 'project_for_session', return_value=None), \
         patch.object(chat_api.chat_store, 'get_state', return_value={'pending': pending}), \
         patch.object(chat_api.agent, 'handle', return_value=reply('đang sửa', 'needs_information')) as agent, \
         patch.object(chat_api, 'keyword_routes', return_value=()) as manager, \
         patch.object(chat_api.student_requests, 'requested_template') as form:
        response = chat_api.chat(request, None)
    assert response.answer == 'đang sửa'
    agent.assert_called_once()
    manager.assert_not_called()
    form.assert_not_called()


def test_duplicate_project_request_is_claimed_before_advisor_runs():
    request = ChatRequest(question='Giải thích đạo hàm', project_id=uuid4(), session_id=uuid4(), request_id=uuid4())
    entered, release = Event(), Event()
    calls, lock = [], Lock()

    def answer(*args):
        with lock:
            calls.append(1)
        entered.set()
        release.wait(timeout=2)
        return reply('Giải thích')

    with patch.object(chat_api, 'require_local_json'), \
         patch.object(chat_api.project_store, 'bind_session'), \
         patch.object(chat_api.project_advisor, 'answer', side_effect=answer):
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(chat_api.chat, request, None)
            assert entered.wait(timeout=2)
            second = pool.submit(chat_api.chat, request, None)
            try:
                second.result(timeout=0.5)
            except TimeoutError:
                pass
            finally:
                release.set()
            responses = [first.result(timeout=3), second.result(timeout=3)]
    assert len(calls) == 1
    assert any(item.task_status == 'waiting' for item in responses)


def test_failed_project_read_can_retry_same_request_id():
    request = ChatRequest(question='Giải thích đạo hàm', project_id=uuid4(), session_id=uuid4(), request_id=uuid4())
    with patch.object(chat_api, 'require_local_json'), \
         patch.object(chat_api.project_store, 'bind_session'), \
         patch.object(chat_api.project_advisor, 'answer', side_effect=[RuntimeError('unavailable'), reply('đã thử lại')]) as advisor:
        with pytest.raises(RuntimeError):
            chat_api.chat(request, None)
        result = chat_api.chat(request, None)
    assert result.answer == 'đã thử lại'
    assert advisor.call_count == 2


def test_two_distinct_requests_in_same_session_do_not_run_concurrently():
    session = uuid4()
    requests = [ChatRequest(question='/hoi học phí bao nhiêu', session_id=session, request_id=uuid4()) for _ in range(2)]
    entered, release = Event(), Event()
    calls, lock = [], Lock()

    def answer(*_args, **_kwargs):
        with lock:
            calls.append(1)
        entered.set()
        release.wait(timeout=2)
        result = reply('đã xử lý')
        result.retrieval.linear = True
        return result

    with patch.object(chat_api, 'require_local_json'), \
         patch.object(chat_api.project_store, 'project_for_session', return_value=None), \
         patch.object(chat_api.service, 'answer', side_effect=answer):
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(chat_api.chat, requests[0], None)
            assert entered.wait(timeout=2)
            second = pool.submit(chat_api.chat, requests[1], None)
            try:
                second.result(timeout=0.5)
            except TimeoutError:
                pass
            finally:
                release.set()
            responses = [first.result(timeout=3), second.result(timeout=3)]
    assert len(calls) == 1
    assert any(item.task_status == 'waiting' for item in responses)
