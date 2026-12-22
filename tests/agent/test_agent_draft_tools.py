"""Drafting tools of the main path (docs/agent_main_path_plan.md 5d): registration and the form card.

Both end the run without doing anything outside: a registration draft waits in the TaskAgent's card «Cho phép một
lần» (the portal is never opened here), and the form card is the one the keyword route shows, which sends nothing.
"""
from __future__ import annotations

import dataclasses
from datetime import datetime

import pytest

from app.core.agent import runtime as agent_runtime
from app.core.agent import tools as agent_tools
from app.core.tasks.intent_schema import Intent
from app.core.tasks.task_agent import TaskAgent
from app.skill_runtime.academic_registration import task_courses, task_registration

NOW = datetime.fromisoformat('2026-12-03T12:00:00+07:00')


@pytest.fixture
def main_path(monkeypatch):
    monkeypatch.setattr(agent_tools, 'settings', dataclasses.replace(agent_tools.settings, agent_main_path=True))
    monkeypatch.setattr(agent_runtime.chat_store, 'put_state', lambda session, state: None)


def run(monkeypatch, decisions, goal='Đăng ký giúp mình', image_text=''):
    steps = iter([agent_runtime.Decision(tool=tool, arguments=arguments) for tool, arguments in decisions])
    monkeypatch.setattr(agent_runtime, 'decide', lambda context, timeout: next(steps))
    state = {'pending': None, 'history': []}
    result = agent_runtime.run(TaskAgent(), Intent(action='agent_run'), state, 'session', NOW, goal, image_text)
    return result, state


def test_the_tools_are_offered_only_on_the_main_path():
    assert agent_tools.find('draft_registration') is None and agent_tools.find('open_request_form') is None


def test_a_course_registration_waits_in_the_task_agent(main_path, monkeypatch):
    # "Đăng ký học phần" on ctt-sis is drafted like a class: ctt-sis is opened only after «Cho phép một lần».
    opened = []
    monkeypatch.setattr(task_courses, 'portal', type('Portal', (), {'__getattr__': lambda self, name: opened.append(name)})())
    result, state = run(monkeypatch, [('draft_registration', {'kind': 'course', 'semester': '20261',
                                                              'items': [{'course_code': 'it3080'}]})])
    assert opened == []
    assert state['pending']['intent']['action'] == 'course_register'
    assert state['pending']['selection'] == [{'course_code': 'IT3080'}] and state['pending']['term'] == '20261'
    assert 'IT3080' in result.answer and 'ctt-sis' in result.answer and result.task_status == 'awaiting_confirmation'


def test_a_class_cancellation_waits_in_the_task_agent(main_path, monkeypatch):
    opened = []
    monkeypatch.setattr(task_registration, 'portal', type('Portal', (), {'__getattr__': lambda self, name: opened.append(name)})())
    result, state = run(monkeypatch, [('draft_registration', {'kind': 'class', 'operation': 'cancel',
                                                              'items': [{'class_code': '161234'}]})])
    assert opened == []  # the portal is touched only after «Cho phép một lần»
    assert state['pending']['intent']['action'] == 'class_register'
    assert state['pending']['intent']['registration_operation'] == 'cancel'
    assert state['agent_run']['status'] == 'drafted' and state['agent_run']['pending_id'] == state['pending']['id']
    assert agent_runtime.tool_title('draft_registration', {'kind': 'class', 'operation': 'cancel', 'items': [{}]}) ==         'Lập bản nháp hủy lớp: 1 mục'


def test_a_registration_entry_needs_a_code(main_path):
    with pytest.raises(ValueError):
        agent_tools.find('draft_registration').arguments.model_validate({'items': [{'title': 'Giải tích'}]})


def test_the_form_card_opens_and_nothing_waits(main_path, monkeypatch):
    result, state = run(monkeypatch, [('open_request_form', {'template_id': 'leave'})], 'Mình muốn bảo lưu')
    assert {'type': 'student_request_form', 'template_id': 'leave'} in result.actions
    assert state['pending'] is None and state['agent_run']['status'] == 'completed'
    assert 'Đơn xin nghỉ học dài hạn' in result.answer


def test_the_form_follows_the_students_words_when_no_template_is_named(main_path, monkeypatch):
    result, _ = run(monkeypatch, [('open_request_form', {'topic': 'xin phúc tra điểm môn Giải tích'})])
    assert {'type': 'student_request_form', 'template_id': 'grade_review'} in result.actions


def test_an_unknown_template_is_observed_and_the_model_asks(main_path, monkeypatch):
    result, state = run(monkeypatch, [('open_request_form', {'template_id': 'visa'}),
                                      ('ask', {'question': 'Bạn cần đơn gì?'})])
    assert result.task_status == 'needs_information'
    assert 'error' in state['agent_run']['trace'][0] and state['pending'] is None


# compose_message (plan 5h): a free email on a card; the recipient only when the student wrote it.

MESSAGE = {'subject': 'Xin hẹn gặp', 'body': 'Kính gửi thầy,\n\nEm xin hẹn gặp thầy.\n\nEm cảm ơn thầy.'}


def message_card(result):
    [card] = [action for action in result.actions if action['type'] == 'student_message_draft']
    return card


def test_compose_message_is_offered_only_on_the_main_path():
    assert agent_tools.find('compose_message') is None


def test_the_message_card_opens_and_nothing_waits(main_path, monkeypatch):
    result, state = run(monkeypatch, [('compose_message', {**MESSAGE, 'to': 'an.nv@hust.edu.vn'})],
                        'Viết mail cho thầy An.NV@hust.edu.vn xin hẹn gặp')
    assert message_card(result) == {'type': 'student_message_draft', 'to': 'an.nv@hust.edu.vn', **MESSAGE}
    assert state['pending'] is None and state['agent_run']['status'] == 'completed'
    assert '«Xác nhận gửi»' in result.answer
    # The trace keeps no text of the message.
    assert state['agent_run']['trace'][-1]['result'] == {'status': 'needs_information', 'recipient': True, 'subject_chars': 11, 'body_chars': len(MESSAGE['body'])}


def test_any_address_the_student_wrote_is_filled_in(main_path, monkeypatch):
    result, _ = run(monkeypatch, [('compose_message', {**MESSAGE, 'to': 'ban.than@gmail.com'})],
                    'Viết mail cho ban.than@gmail.com rủ đi học nhóm')
    assert message_card(result)['to'] == 'ban.than@gmail.com'


@pytest.mark.parametrize('to, goal', [
    ('an.nv@hust.edu.vn', 'Viết mail cho thầy An xin hẹn gặp'),     # the model guessed the address
    ('an.nv@gmail.com', 'Viết mail cho bạn An'),                      # the same, outside the school
])
def test_a_recipient_the_student_did_not_write_is_left_empty(main_path, monkeypatch, to, goal):
    result, _ = run(monkeypatch, [('compose_message', {**MESSAGE, 'to': to})], goal)
    assert message_card(result)['to'] == '' and 'gõ địa chỉ email người nhận' in result.answer


@pytest.mark.parametrize('to', ['', '[email đã che]'])
def test_the_one_address_the_student_wrote_is_filled_in_although_the_model_saw_it_masked(main_path, monkeypatch, to):
    """The model gets the student's words through pii.redact_user_data, so it cannot copy the address (B3, 2026-12-22)."""
    result, _ = run(monkeypatch, [('compose_message', {**MESSAGE, 'to': to})],
                    'Soạn email gửi An.NV@hust.edu.vn xin hẹn gặp')
    assert message_card(result)['to'] == 'an.nv@hust.edu.vn' and 'gõ địa chỉ email người nhận' not in result.answer


def test_with_two_addresses_written_the_student_picks(main_path, monkeypatch):
    result, _ = run(monkeypatch, [('compose_message', {**MESSAGE, 'to': '[email đã che]'})],
                    'Soạn email gửi an@hust.edu.vn, cc binh@hust.edu.vn')
    assert message_card(result)['to'] == ''


def test_the_model_sees_the_mark_it_may_give_back():
    from app.core.pii import REDACTED_EMAIL, redact_user_data
    assert REDACTED_EMAIL in redact_user_data('gửi an@hust.edu.vn')


def test_an_address_of_the_procedures_table_may_be_filled_in(main_path, monkeypatch):
    from app.skill_runtime.student_requests import agent_tools as request_tools
    monkeypatch.setattr(request_tools, 'table_addresses', lambda: {'dt@hust.edu.vn'})
    result, _ = run(monkeypatch, [('compose_message', {**MESSAGE, 'to': 'DT@hust.edu.vn'})], 'Hỏi phòng đào tạo')
    assert message_card(result)['to'] == 'DT@hust.edu.vn'


def test_the_message_tool_imports_no_mail_module():
    import ast
    from pathlib import Path
    for name in ('agent_tools.py', 'message_rules.py'):
        tree = ast.parse(Path('app/skill_runtime/student_requests', name).read_text(encoding='utf-8'))
        imported = {alias.name for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))
                    for alias in node.names}
        assert not imported & {'mail_send', 'mail_providers'}, name
