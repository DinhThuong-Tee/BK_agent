"""A message with two jobs when the run ends at a card: the question is still answered above the card (run_end.with_answer)
and «làm nốt phần còn lại» goes on with the first message's goal (agent/rest.py). No model call.

Both from the failed cases don04 and don05 of evals/agent/multi_step.jsonl (2026-12-22)."""
from __future__ import annotations

from uuid import uuid4

import pytest

from app import chat_store
from app.core.agent import answer as agent_answer
from app.core.agent import rest
from app.core.agent import runtime as agent_runtime
from tests.agent.test_agent_main_path import Decisions, ask, client, flag, regulations  # noqa: F401 (fixtures)

TWO_JOBS = 'Soạn email gửi chi.leminh@hust.edu.vn xin nghỉ học vì bị ốm, rồi đặt lịch Nộp giấy khám ngày 9/12/2099 từ 9h đến 9h30.'
MAIL = ('compose_message', {'subject': 'Xin nghỉ học', 'body': 'Em xin nghỉ học vì bị ốm.', 'to': '[email đã che]'})
MAIL_AGAIN = ('compose_message', {'subject': 'Xin phép nghỉ học', 'body': 'Em xin phép nghỉ vì ốm.', 'to': ''})
EVENT = ('draft_calendar_change', {'operation': 'add', 'events': [
    {'title': 'Nộp giấy khám', 'day': '2099-12-09', 'start': '09:00', 'end': '09:30'}]})
REST = 'Làm nốt phần còn lại giúp mình.'
FORM = ('open_request_form', {'template_id': 'leave'})
SEARCH = ('search_regulations', {'query': 'bảo lưu tối đa bao nhiêu học kỳ'})


def decide(monkeypatch, *steps):
    decisions = Decisions(*steps)
    monkeypatch.setattr(agent_runtime, 'decide', decisions)
    return decisions


def cards(result, kind):
    return [action for action in result['actions'] if action['type'] == kind]


def test_the_rest_goes_on_with_the_first_messages_goal(client, flag, monkeypatch):
    session = str(uuid4())
    decide(monkeypatch, MAIL)
    first = ask(client, TWO_JOBS, session)
    assert cards(first, 'student_message_draft')[0]['to'] == 'chi.leminh@hust.edu.vn'
    run = chat_store.get_state(session)['agent_run']['id']
    decisions = decide(monkeypatch, EVENT)
    second = ask(client, REST, session)
    assert second['task_status'] == 'awaiting_confirmation'
    context = decisions.contexts[0]
    assert context['goal'] == TWO_JOBS and context['followup'] == REST
    assert [item['tool'] for item in context['observations']] == ['compose_message']  # what is already made
    assert chat_store.get_state(session)['agent_run']['id'] == run


def test_the_same_card_again_is_refused_once_and_the_model_does_the_rest(client, flag, monkeypatch):
    session = str(uuid4())
    decide(monkeypatch, MAIL)
    ask(client, TWO_JOBS, session)
    decisions = decide(monkeypatch, MAIL_AGAIN, EVENT)
    result = ask(client, REST, session)
    assert not cards(result, 'student_message_draft') and result['task_status'] == 'awaiting_confirmation'
    assert decisions.contexts[1]['observations'][-1]['error'] == rest.REPEATED


def test_a_card_the_model_insists_on_keeps_the_recipient(client, flag, monkeypatch):
    session = str(uuid4())
    decide(monkeypatch, MAIL)
    ask(client, TWO_JOBS, session)
    decide(monkeypatch, MAIL_AGAIN, ('compose_message', {**MAIL_AGAIN[1], 'subject': 'Thư khác'}))
    card = cards(ask(client, REST, session), 'student_message_draft')[0]
    assert card['to'] == 'chi.leminh@hust.edu.vn' and card['subject'] == 'Thư khác'


def test_a_saved_calendar_first_then_the_email(client, flag, monkeypatch):
    session = str(uuid4())
    decide(monkeypatch, EVENT)
    card = cards(ask(client, TWO_JOBS, session), 'confirm_draft')[0]
    saved = ask(client, 'Xác nhận', session, control='confirm', draft_id=card['draft_id'], draft_hash=card['draft_hash'])
    assert saved['task_status'] == 'done', saved['answer']
    decide(monkeypatch, MAIL)
    result = ask(client, REST, session)
    assert cards(result, 'student_message_draft')[0]['to'] == 'chi.leminh@hust.edu.vn'


def test_which_messages_ask_for_the_rest(flag):
    ended = {'status': 'completed', 'trace': [{'tool': 'compose_message', 'result': {'recipient': True}}]}
    for text in (REST, 'làm nốt đi', 'làm nốt', 'Xử lý nốt việc còn lại nhé', 'tiếp tục phần còn lại', 'lam not phan con lai'):
        assert rest.asked_for(text, ended), text
    for text in ('Phần còn lại của học phí là bao nhiêu?', 'Đặt lịch họp nhóm ngày mai lúc 9h', 'làm nốt bài tập lớn giúp mình',
                 'Soạn lại thư cho ngắn hơn', 'Quy định học lại?', ''):
        assert not rest.asked_for(text, ended), text
    assert not rest.asked_for(REST, {**ended, 'status': 'cancelled'})
    assert not rest.asked_for(REST, {'status': 'completed', 'trace': [{'tool': 'search_regulations', 'result': {}}]})
    assert not rest.asked_for(REST, {})


def test_flag_off_has_no_rest():
    assert not rest.asked_for(REST, {'status': 'completed', 'trace': [{'tool': 'compose_message', 'result': {}}]})


def test_a_question_and_a_form_in_one_message_get_both(client, flag, monkeypatch):
    regulations(monkeypatch)
    decide(monkeypatch, SEARCH, FORM)
    result = ask(client, 'Cho mình biết được bảo lưu tối đa bao nhiêu học kỳ, và mở luôn mẫu đơn', str(uuid4()))
    assert result['answer'].startswith('Học lại theo Điều 10.\n\n') and result['citations']
    assert cards(result, 'student_request_form') == [{'type': 'student_request_form', 'template_id': 'leave'}]
    assert result['task_status'] == 'needs_information'  # as the card alone


@pytest.mark.parametrize('text, steps', [
    ('Mở giúp mình mẫu đơn bảo lưu', [SEARCH, FORM]),                      # read to choose the form: not asked
    ('Bảo lưu tối đa bao nhiêu học kỳ? Mở luôn mẫu đơn', [FORM]),           # nothing was read
])
def test_otherwise_the_card_is_alone(client, flag, monkeypatch, text, steps):
    regulations(monkeypatch)
    monkeypatch.setattr(agent_answer, 'compose', lambda *args, **kwargs: pytest.fail('no answer is written'))
    decide(monkeypatch, *steps)
    result = ask(client, text, str(uuid4()))
    assert cards(result, 'student_request_form') and not result['citations']


def test_the_card_stays_when_its_answer_fails(client, flag, monkeypatch):
    regulations(monkeypatch)

    def broken(*args, **kwargs):
        raise ValueError('no answer')
    monkeypatch.setattr(agent_answer, 'compose', broken)
    decide(monkeypatch, SEARCH, FORM)
    result = ask(client, 'Bảo lưu tối đa bao nhiêu học kỳ? Mở luôn mẫu đơn', str(uuid4()))
    assert cards(result, 'student_request_form') and result['answer'].startswith('Mình chưa soạn được phần trả lời')
