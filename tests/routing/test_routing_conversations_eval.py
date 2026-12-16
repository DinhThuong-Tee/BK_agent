"""Offline multi-turn routing/state evaluation; external writes are mocked.

The five inputs in each group are distinct conversations.  The semantic
classifier is stubbed only where noted, so these tests do not claim to measure
the accuracy of an external language model.
"""
from datetime import datetime, timedelta
from contextlib import ExitStack
import json
import os
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from app import chat_store
from app.core.chat import api as chat_api
from app.core.tasks import intents as task_intents
from app.skill_runtime.personal_calendar import telegram_calendar
from mcp_servers.services.study_profile import private_graph
from app.core.tasks.task_agent import TaskAgent
from app.schemas import ChatRequest
from app.core.tasks.helpers import reply
from app.core.tasks.intent_schema import Intent
from app.skill_runtime.custom_skills import skills as custom_skills

NOW = datetime(2026, 11, 3, 10, 0, tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))


@pytest.fixture
def dialogue(tmp_path, monkeypatch):
    monkeypatch.setattr(chat_store, 'DB_PATH', tmp_path / 'chat.db')
    monkeypatch.setattr(chat_store, 'postgres_url', lambda: '')
    monkeypatch.setattr(private_graph, 'DB_PATH', tmp_path / 'graph.db')
    monkeypatch.setattr(telegram_calendar, 'DB_PATH', tmp_path / 'calendar.db')
    monkeypatch.setattr(telegram_calendar, 'is_connected', lambda: True)
    monkeypatch.setattr(private_graph, 'schedule', lambda: [])
    monkeypatch.setattr(private_graph, 'detect_schedule_conflict', lambda *args: [])
    monkeypatch.setattr(task_intents, 'settings', SimpleNamespace(intent_api_key=None, intent_local_fast_path=True))
    clock = [NOW]
    monkeypatch.setattr('app.core.tasks.task_agent.now_local', lambda: clock[0])
    writes = []
    monkeypatch.setattr(telegram_calendar, 'save_events', lambda events, update=False: writes.append(events))
    session = uuid4()
    agent = [TaskAgent()]
    seen = set()

    def ask(text, *, request_id=None, draft_id=None, intent=None, session_id=None,
            expected_branch=None, expect_write=False):
        payload = {'question': text, 'session_id': session_id or session, 'request_id': request_id or uuid4()}
        if draft_id is not None:
            payload['draft_id'] = draft_id
        request = ChatRequest.model_validate(payload)
        request_key = (str(payload['session_id']), str(payload['request_id']))
        was_seen = request_key in seen
        seen.add(request_key)
        before = len(writes)
        with ExitStack() as stack:
            execute = stack.enter_context(patch.object(agent[0], 'execute', wraps=agent[0].execute))
            if intent is not None:
                stack.enter_context(patch.object(task_intents, 'extract', return_value=intent))
            response = agent[0].handle(request)
        if execute.called:
            actual_branch = execute.call_args.args[0].action
        elif was_seen:
            actual_branch = 'replay'
        elif response is not None and 'hết hạn' in response.answer.lower():
            actual_branch = 'expired'
        else:
            actual_branch = 'advisory' if response is None else 'other'
        if expected_branch and (log_path := os.getenv('BK_ROUTING_EVAL_LOG')):
            with open(log_path, 'a', encoding='utf-8') as output:
                output.write(json.dumps({'text': text, 'expected': expected_branch, 'actual': actual_branch,
                                         'unexpected_write': len(writes) > before and not expect_write,
                                         'duplicate_write': was_seen and len(writes) > before}, ensure_ascii=False) + '\n')
        if expected_branch:
            assert actual_branch == expected_branch
        return response

    def create(title='Họp'):
        # Fixed semantic result isolates the downstream routing/state machine.
        intent = Intent(action='calendar_add', continuation=False, events=[{
            'title': title, 'day': '2026-11-04', 'start': '14:00',
        }])
        response = ask('Tạo lịch ' + title, intent=intent, expected_branch='calendar_add')
        assert response.task_status == 'awaiting_confirmation'
        return chat_store.get_state(str(session))['pending']['id']

    def reconstruct():
        agent[0] = TaskAgent()

    def ask_api(text, *, expected_branch, intent=None, project_id=None, session_id=None, selected=()):
        request = ChatRequest(question=text, session_id=session_id or session, request_id=uuid4(), project_id=project_id)
        before = len(writes)
        answer = reply('Tư vấn học vụ')
        answer.retrieval.linear = True
        with ExitStack() as stack:
            stack.enter_context(patch.object(chat_api, 'require_local_json'))
            stack.enter_context(patch.object(chat_api, 'agent', agent[0]))
            stack.enter_context(patch.object(chat_api.project_store, 'project_for_session', return_value=None))
            stack.enter_context(patch.object(chat_api.project_store, 'bind_session'))
            skill = stack.enter_context(patch.object(custom_skills, 'execute_skills', return_value=reply('Skill')))
            project = stack.enter_context(patch.object(chat_api.project_advisor, 'answer', return_value=reply('Dự án')))
            advisor = stack.enter_context(patch.object(chat_api.service, 'answer', return_value=answer))
            stack.enter_context(patch.object(chat_api, 'select_skills', return_value=(list(selected), 'test')))
            stack.enter_context(patch.object(chat_api, 'keyword_routes', return_value=()))
            stack.enter_context(patch.object(chat_api.student_requests, 'requested_template', return_value=None))
            stack.enter_context(patch.object(chat_api, 'settings', SimpleNamespace(
                agent_orchestrator_enabled=False)))
            if intent is not None:
                stack.enter_context(patch.object(task_intents, 'extract', return_value=intent))
            response = chat_api.chat(request, None)
        actual = 'user_skill' if skill.called else ('project' if project.called else ('advisory' if advisor.called else 'other'))
        if log_path := os.getenv('BK_ROUTING_EVAL_LOG'):
            with open(log_path, 'a', encoding='utf-8') as output:
                output.write(json.dumps({'text': text, 'expected': expected_branch, 'actual': actual,
                                         'unexpected_write': len(writes) > before, 'duplicate_write': False}, ensure_ascii=False) + '\n')
        assert actual == expected_branch
        return response

    return SimpleNamespace(ask=ask, ask_api=ask_api, create=create, session=session, clock=clock, writes=writes, reconstruct=reconstruct)


# Each parameter records one dialogue: text, expected branch per turn, final state.
IDLE_CONFIRMATIONS = [
    ('ok', 'confirm_or_clarify', 'idle'), ('đúng', 'confirm_or_clarify', 'idle'),
    ('vâng', 'confirm_or_clarify', 'idle'), ('xác nhận', 'confirm_or_clarify', 'idle'),
    ('chốt lịch', 'confirm_or_clarify', 'idle'),
]
NEGATIONS = [
    ('thôi', 'cancel', 'idle'), ('hủy', 'cancel', 'idle'), ('không', 'cancel', 'idle'),
    ('thôi hủy', 'cancel', 'idle'), ('dừng lại', 'cancel', 'idle'),
    ('Thôi, không làm nữa', 'cancel', 'idle'), ('Không cần nữa', 'cancel', 'idle'),
]
CONFIRMATIONS = ['ok', 'đúng', 'vâng', 'xác nhận', 'chốt lịch']
TITLES = ['Họp', 'Ôn tập', 'Đọc sách', 'Đi làm', 'Học nhóm']


@pytest.mark.parametrize(('text', 'branch', 'final_state'), IDLE_CONFIRMATIONS)
def test_idle_confirmation_never_writes(dialogue, text, branch, final_state):
    result = dialogue.ask(text, expected_branch='confirm')
    repeated = dialogue.ask(text, expected_branch='confirm')
    assert result.task_status != 'done'
    assert repeated.task_status != 'done'
    assert dialogue.writes == []
    assert chat_store.get_state(str(dialogue.session))['pending'] is None


@pytest.mark.parametrize(('text', 'branch', 'final_state'), NEGATIONS)
def test_cancel_active_draft(dialogue, text, branch, final_state):
    draft_id = dialogue.create()
    dialogue.ask(text, draft_id=draft_id, expected_branch='cancel')
    assert dialogue.writes == []
    assert chat_store.get_state(str(dialogue.session))['pending'] is None


@pytest.mark.parametrize('text', CONFIRMATIONS)
def test_confirm_matching_draft_once(dialogue, text):
    draft_id = dialogue.create()
    result = dialogue.ask(text, draft_id=draft_id, expected_branch='confirm', expect_write=True)
    assert result.task_status == 'done'
    assert len(dialogue.writes) == 1
    assert chat_store.get_state(str(dialogue.session))['pending'] is None


@pytest.mark.parametrize('title', TITLES)
def test_old_draft_id_cannot_confirm_new_draft(dialogue, title):
    old_id = dialogue.create('Bản cũ')
    new_id = dialogue.create(title)
    assert new_id != old_id
    result = dialogue.ask('ok', draft_id=old_id, expected_branch='confirm')
    assert result.task_status != 'done'
    assert dialogue.writes == []
    assert chat_store.get_state(str(dialogue.session))['pending']['id'] == new_id


@pytest.mark.parametrize('text', CONFIRMATIONS)
def test_confirm_without_explicit_id_cannot_commit(dialogue, text):
    draft_id = dialogue.create()
    result = dialogue.ask(text, expected_branch='confirm')
    assert result.task_status != 'done'
    assert dialogue.writes == []
    assert chat_store.get_state(str(dialogue.session))['pending']['id'] == draft_id


@pytest.mark.parametrize('text', CONFIRMATIONS)
def test_expired_draft_cannot_be_confirmed(dialogue, text):
    draft_id = dialogue.create()
    dialogue.clock[0] += timedelta(minutes=16)
    result = dialogue.ask(text, draft_id=draft_id, expected_branch='expired')
    assert result.task_status != 'done'
    assert dialogue.writes == []
    assert 'hết hạn' in result.answer.lower()


@pytest.mark.parametrize('title', TITLES)
def test_repeated_request_id_replays_one_write(dialogue, title):
    draft_id = dialogue.create(title)
    request_id = uuid4()
    first = dialogue.ask('ok', request_id=request_id, draft_id=draft_id, expected_branch='confirm', expect_write=True)
    again = dialogue.ask('ok', request_id=request_id, draft_id=draft_id, expected_branch='replay')
    assert first.model_dump() == again.model_dump()
    assert len(dialogue.writes) == 1


@pytest.mark.parametrize('title', TITLES)
def test_draft_survives_agent_reconstruction(dialogue, title):
    draft_id = dialogue.create(title)
    restored = chat_store.get_state(str(dialogue.session))['pending']
    assert restored['id'] == draft_id
    dialogue.reconstruct()
    result = dialogue.ask('ok', draft_id=draft_id, expected_branch='confirm', expect_write=True)
    assert result.task_status == 'done'
    assert len(dialogue.writes) == 1


@pytest.mark.parametrize('title', TITLES)
def test_other_session_cannot_confirm_draft(dialogue, title):
    draft_id = dialogue.create(title)
    result = dialogue.ask('ok', draft_id=draft_id, session_id=uuid4(), expected_branch='confirm')
    assert result.task_status != 'done'
    assert dialogue.writes == []
    assert chat_store.get_state(str(dialogue.session))['pending']['id'] == draft_id


def test_edit_invalidates_old_draft_id(dialogue):
    old_id = dialogue.create()
    edited = Intent(action='calendar_add', continuation=True, events=[{
        'title': 'Họp', 'day': '2026-11-04', 'start': '15:00',
    }])
    response = dialogue.ask('Đổi sang 15h', intent=edited, expected_branch='calendar_add')
    assert response.task_status == 'awaiting_confirmation'
    new_id = chat_store.get_state(str(dialogue.session))['pending']['id']
    assert new_id != old_id
    assert dialogue.ask('ok', draft_id=old_id, expected_branch='confirm').task_status != 'done'
    assert dialogue.writes == []
    assert dialogue.ask('ok', draft_id=new_id, expected_branch='confirm', expect_write=True).task_status == 'done'
    assert len(dialogue.writes) == 1


def test_incomplete_draft_expires_before_followup(dialogue):
    incomplete = Intent(action='calendar_add', events=[{'title': 'Họp', 'day': '2026-11-04'}])
    first = dialogue.ask('Tạo lịch họp ngày mai', intent=incomplete, expected_branch='calendar_add')
    assert first.task_status == 'needs_information'
    pending = chat_store.get_state(str(dialogue.session))['pending']
    assert pending['expires_at']
    dialogue.clock[0] += timedelta(minutes=16)
    result = dialogue.ask('14h', expected_branch='expired')
    assert 'hết hạn' in result.answer.lower()
    assert dialogue.writes == []
    assert chat_store.get_state(str(dialogue.session))['pending'] is None


@pytest.mark.parametrize('text', ['ok nhưng đổi giờ', 'ừ nhưng đổi sang 9h', 'vâng nhưng chưa chốt', 'xác nhận sau khi sửa', 'đúng nhưng khoan'])
def test_ambiguous_confirmation_never_executes(dialogue, text):
    draft_id = dialogue.create()
    # Model misclassification must not authorize a write.
    result = dialogue.ask(text, draft_id=draft_id, intent=Intent(action='confirm'), expected_branch='clarify')
    assert result.task_status != 'done'
    assert dialogue.writes == []
    assert chat_store.get_state(str(dialogue.session))['pending']['id'] == draft_id


@pytest.mark.parametrize('text', ['Chưa đâu, để mình suy nghĩ thêm', 'khoan đã', 'để mai tính'])
def test_hesitation_misread_as_cancel_keeps_the_draft(dialogue, text):
    draft_id = dialogue.create()
    # Only a typed cancel word ("hủy", "thôi", "dừng"…) or the cancel button may drop a draft.
    result = dialogue.ask(text, draft_id=draft_id, intent=Intent(action='cancel'), expected_branch='clarify')
    assert 'hủy bản nháp hay tiếp tục' in result.answer
    assert chat_store.get_state(str(dialogue.session))['pending']['id'] == draft_id


@pytest.mark.parametrize('text, clarification, branch', [
    # The model offers the rule as one reading: the rule is answered (rerun of the 79 poor answers, 2026-11-22).
    ('em không thi được hôm đó', 'Bạn muốn hỏi quy định về hoãn thi, hay soạn đơn xin hoãn thi?', 'advisory'),
    ('gia đình có việc phải nghỉ', 'Bạn muốn hỏi thủ tục xin nghỉ, hay muốn mình soạn đơn?', 'advisory'),
    # Only an example names a rule, the message names no topic, or it carries a class code: still asked back.
    ('vậy có được không', 'Bạn đang hỏi về việc gì (ví dụ: quy định học vụ, đăng ký)?', 'clarify'),
    ('vậy có được không', 'Bạn hỏi việc gì? Ví dụ quy định học vụ hay đăng ký lớp.', 'clarify'),
    ('đổi lớp 742001 được không', 'Bạn muốn hỏi quy định đổi lớp hay muốn mình hủy lớp 742001?', 'clarify'),
    ('đăng ký giúp mình lớp với', 'Bạn muốn đăng ký lớp nào? Cho mình mã lớp.', 'clarify'),
])
def test_asked_back_with_the_rule_as_a_reading_answers_the_rule(dialogue, text, clarification, branch):
    dialogue.ask(text, intent=Intent(action='clarify', clarification=clarification), expected_branch=branch)


def test_asked_back_rule_reading_keeps_a_pending_draft(dialogue):
    draft_id = dialogue.create()
    dialogue.ask('em không thi được hôm đó', draft_id=draft_id, expected_branch='clarify',
                 intent=Intent(action='clarify', clarification='Bạn muốn hỏi quy định về hoãn thi hay sửa bản nháp?'))
    assert chat_store.get_state(str(dialogue.session))['pending']['id'] == draft_id


@pytest.mark.parametrize('title', TITLES)
def test_academic_interruption_preserves_pending_and_can_confirm(dialogue, title):
    draft_id = dialogue.create(title)
    response = dialogue.ask_api('Điều kiện tốt nghiệp là gì?', expected_branch='advisory',
                                intent=Intent(action='advisory', query='Điều kiện tốt nghiệp là gì?'))
    assert 'bản nháp' in response.answer.lower()
    assert chat_store.get_state(str(dialogue.session))['pending']['id'] == draft_id
    assert dialogue.ask('ok', draft_id=draft_id, expected_branch='confirm', expect_write=True).task_status == 'done'
    assert len(dialogue.writes) == 1


@pytest.mark.parametrize('title', TITLES)
def test_user_skill_interrupt_preserves_pending_and_can_confirm(dialogue, title):
    # «/skill <id>» is gone (owner, 2026-12-11): the selector picks the user skill from the plain request.
    draft_id = dialogue.create(title)
    response = dialogue.ask_api('Giúp tôi lập kế hoạch ôn thi', expected_branch='user_skill', selected=['study-plan'],
                                intent=Intent(action='advisory', query='Giúp tôi lập kế hoạch ôn thi'))
    assert response.answer.startswith('Skill')
    assert chat_store.get_state(str(dialogue.session))['pending']['id'] == draft_id
    assert dialogue.ask('ok', draft_id=draft_id, expected_branch='confirm', expect_write=True).task_status == 'done'
    assert len(dialogue.writes) == 1


@pytest.mark.parametrize('title', TITLES)
def test_project_chat_in_other_session_keeps_personal_draft(dialogue, title):
    draft_id = dialogue.create(title)
    response = dialogue.ask_api('Giải thích đạo hàm', expected_branch='project', project_id=uuid4(), session_id=uuid4())
    assert response.answer == 'Dự án'
    assert chat_store.get_state(str(dialogue.session))['pending']['id'] == draft_id
    assert dialogue.ask('ok', draft_id=draft_id, expected_branch='confirm', expect_write=True).task_status == 'done'
    assert len(dialogue.writes) == 1


@pytest.mark.parametrize('title', TITLES)
def test_missing_hour_followup_preserves_known_fields(dialogue, title):
    missing = Intent(action='calendar_add', continuation=False, events=[{'title': title, 'day': '2026-11-04'}])
    first = dialogue.ask('Tạo lịch ngày mai', intent=missing, expected_branch='calendar_add')
    assert first.task_status == 'needs_information'
    state = chat_store.get_state(str(dialogue.session))
    partial = Intent(action='calendar_add', continuation=True, events=[{'start': '14:00'}])
    completed = task_intents.complete_context(partial, state)
    second = dialogue.ask('14h', intent=completed, expected_branch='calendar_add')
    assert second.task_status == 'awaiting_confirmation'
    pending = chat_store.get_state(str(dialogue.session))['pending']
    assert pending['intent']['events'][0]['title'] == title
    assert pending['intent']['events'][0]['day'] == '2026-11-04'
    assert dialogue.ask('ok', draft_id=pending['id'], expected_branch='confirm', expect_write=True).task_status == 'done'
    assert len(dialogue.writes) == 1


@pytest.mark.parametrize('title', TITLES)
def test_missing_hour_then_advisory_keeps_draft(dialogue, title):
    missing = Intent(action='calendar_add', continuation=False, events=[{'title': title, 'day': '2026-11-04'}])
    assert dialogue.ask('Tạo lịch ngày mai', intent=missing, expected_branch='calendar_add').task_status == 'needs_information'
    old_id = chat_store.get_state(str(dialogue.session))['pending']['id']
    response = dialogue.ask_api('Điều kiện tốt nghiệp là gì?', expected_branch='advisory',
                                intent=Intent(action='advisory', query='Điều kiện tốt nghiệp là gì?'))
    assert 'bản nháp' in response.answer.lower()
    state = chat_store.get_state(str(dialogue.session))
    assert state['pending']['id'] == old_id
    completed = task_intents.complete_context(Intent(action='calendar_add', continuation=True, events=[{'start': '14:00'}]), state)
    assert dialogue.ask('14h', intent=completed, expected_branch='calendar_add').task_status == 'awaiting_confirmation'
    assert chat_store.get_state(str(dialogue.session))['pending']['intent']['events'][0]['title'] == title
    assert dialogue.writes == []


@pytest.mark.parametrize('title', TITLES)
def test_uncertain_failure_is_not_replayed(dialogue, title):
    draft_id = dialogue.create(title)
    request_id = uuid4()

    def write_then_fail(*args, **kwargs):
        dialogue.writes.append('possibly committed')
        raise RuntimeError('simulated lost response')

    with patch.object(telegram_calendar, 'save_events', side_effect=write_then_fail):
        first = dialogue.ask('ok', request_id=request_id, draft_id=draft_id,
                             expected_branch='confirm', expect_write=True)
        repeated = dialogue.ask('ok', request_id=request_id, draft_id=draft_id, expected_branch='replay')
        resumed = dialogue.ask('tiếp tục', draft_id=draft_id, expected_branch='resume')
    assert first.task_status == repeated.task_status == resumed.task_status == 'interrupted'
    assert len(dialogue.writes) == 1
