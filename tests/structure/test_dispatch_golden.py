"""Golden routing outcomes of POST /v1/chat, recorded before the skill-layer rewrite (docs/improvement_plan.md §2).

Each case sends one message through ``chat_api.chat`` and records:
- ``calls``: the outside-facing steps that ran, in order.
  - Model or service steps: ``agent.handle``, ``select_skills``, ``service.answer``, ``project_advisor``,
    ``execute_skills``.
  - ``agent.handle`` stands for the intent model plus TaskAgent, so the list also shows how many model-backed
    steps a turn costs.
- ``actions``: the response actions, compacted to ``type:detail``.
- ``remembered``: whether the turn was written to history (``remember_advisory``).
- ``reminded``: whether the "bản nháp đang chờ" reminder was appended.

Only these leaves are patched. Keyword routing (``management_skill``, ``requested_template``) runs for real, so
the rewrite can move or rename it without touching this file. When an outcome changes on purpose (for example
the keyword gate in plan §2.3 drops ``agent.handle`` for plain questions), update the expected row in the same
commit and say why in the commit message.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.core.chat import api as chat_api
from app.core.tasks.helpers import reply
from app.schemas import ChatRequest
from app.skill_runtime.custom_skills import skills as custom_skills

PENDING = {'id': 'p-1', 'intent': {'action': 'calendar_add'}, 'awaiting_confirmation': True}


@pytest.fixture(autouse=True)
def isolated_chat_store(tmp_path, monkeypatch):
    monkeypatch.setattr(chat_api.chat_store, 'DB_PATH', tmp_path / 'chat.db')
    monkeypatch.setattr(chat_api.chat_store, 'postgres_url', lambda: '')
    monkeypatch.setattr(chat_api, 'settings', dataclasses.replace(chat_api.settings, agent_orchestrator_enabled=False))


@dataclass(frozen=True)
class Case:
    question: str
    handle: str | None = None      # 'task' → TaskAgent returns a reply; None → advisory; 'real' → not patched
    session: bool = True
    project: bool = False          # request carries project_id
    bound_project: bool = False    # session already belongs to a project (request has none)
    pending: bool = False
    attachment: bool = False
    selected: bool = False         # the user-skill selector picks a skill
    retrieved: bool = True         # regulations retrieval found something


@dataclass(frozen=True)
class Outcome:
    calls: tuple[str, ...] = ()
    actions: tuple[str, ...] = ()
    remembered: bool = False
    reminded: bool = False
    http: int | None = None
    status: str | None = None


def compact(action: dict) -> str:
    detail = action.get('skill_id') or action.get('manager') or action.get('template_id') or ''
    if action['type'] == 'student_request_form':
        detail = action.get('template_id') or ''
    return f"{action['type']}:{detail}" if detail or action['type'] == 'student_request_form' else action['type']


def run(case: Case) -> Outcome:
    calls: list[str] = []
    session_id = uuid4() if case.session else None
    request = ChatRequest(
        question=case.question, session_id=session_id, request_id=uuid4() if case.session else None,
        project_id=uuid4() if case.project else None, attachment_id=uuid4() if case.attachment else None,
    )
    if case.pending:
        chat_api.chat_store.put_state(str(session_id), {'pending': dict(PENDING), 'history': []})

    def leaf(name, result=None):
        def record(*args, **kwargs):
            calls.append(name)
            return result() if callable(result) else result
        return record

    def answer():
        response = reply('Trả lời quy chế')
        response.retrieval.linear = case.retrieved
        return response

    remembered = []
    real_remember = chat_api.agent.remember_advisory
    patches = [
        patch.object(chat_api, 'require_local_json'),
        patch.object(chat_api.project_store, 'bind_session'),
        patch.object(chat_api.project_store, 'project_for_session',
                     return_value={'id': 'p'} if case.bound_project else None),
        patch.object(chat_api.chat_store, 'attachment_text', return_value='Nội dung tệp'),
        patch.object(chat_api.project_advisor, 'answer', side_effect=leaf('project_advisor', lambda: reply('dự án'))),
        patch.object(chat_api, 'select_skills',
                     side_effect=leaf('select_skills', (['study-plan'], 'test') if case.selected else ([], 'test'))),
        patch.object(custom_skills, 'execute_skills', side_effect=leaf('execute_skills', lambda: reply('user skill'))),
        patch.object(chat_api.service, 'answer', side_effect=leaf('service.answer', answer)),
        patch.object(chat_api.agent, 'remember_advisory',
                     side_effect=lambda *a, **k: (remembered.append(True), real_remember(*a, **k))),
    ]
    if case.handle != 'real':
        result = (lambda: reply('Bản nháp tác vụ', 'needs_information')) if case.handle == 'task' else None
        patches.append(patch.object(chat_api.agent, 'handle', side_effect=leaf('agent.handle', result)))
    for item in patches:
        item.start()
    try:
        response = chat_api.chat(request, None)
    except HTTPException as exc:
        return Outcome(calls=tuple(calls), http=exc.status_code)
    finally:
        patch.stopall()
    return Outcome(
        calls=tuple(calls), actions=tuple(compact(action) for action in response.actions),
        remembered=bool(remembered), reminded='bản nháp đang chờ' in response.answer, status=response.task_status,
    )


QA = 'builtin_skill:student-qa'
DOC = 'builtin_skill:document-reader'
ADVISORY_CALLS = ('agent.handle', 'select_skills', 'service.answer')

CASES = {
    # «/skill …» is no longer a command (owner, 2026-12-11): it is ordinary text on the normal chain.
    'slash_skill_is_plain_text': (Case('/skill study-plan ôn thi giữa kỳ'),
                                  Outcome(ADVISORY_CALLS, (QA,), True, status='done')),
    'slash_skill_selected_by_selector': (Case('/skill study-plan ôn thi giữa kỳ', selected=True),
                                         Outcome(('agent.handle', 'select_skills', 'execute_skills'), (), True,
                                                 status='done')),
    'slash_skill_in_project': (Case('/skill study-plan ôn thi', project=True),
                               Outcome(('project_advisor',), ('builtin_skill:study-projects',), True, status='done')),
    'slash_skill_bound_session_409': (Case('/skill study-plan ôn thi', bound_project=True), Outcome(http=409)),
    # «/lich …» likewise: the TaskAgent reads it like any task message.
    'slash_lich_is_plain_text': (Case('/lich 14h30 ngày mai họp nhóm', handle='task'),
                                 Outcome(('agent.handle',), status='needs_information')),
    # Project chat.
    'project_question': (Case('Tóm tắt tài liệu dự án giúp mình', project=True),
                         Outcome(('project_advisor',), ('builtin_skill:study-projects',), True, status='done')),
    'project_attachment': (Case('Đọc tệp này giúp mình', project=True, attachment=True),
                           Outcome(('project_advisor',), ('builtin_skill:study-projects', DOC), True, status='done')),
    # A typed "ok"/"chốt" reaches the TaskAgent only when something waits (main_path.control_intent, goal 4 R1);
    # with nothing waiting it is the project advisor's, without the TaskAgent call it used to make first.
    'project_confirm_goes_to_task_agent': (Case('ok', project=True, pending=True, handle='task'),
                                           Outcome(('agent.handle',), status='needs_information')),
    'project_confirm_without_task_falls_to_advisor': (
        Case('chốt', project=True),
        Outcome(('project_advisor',), ('builtin_skill:study-projects',), True, status='done')),
    'bound_session_409': (Case('Học phí bao nhiêu', bound_project=True), Outcome(http=409)),
    # A pending task is offered every message first.
    'pending_edit': (Case('đổi sang 9h', pending=True, handle='task'),
                     Outcome(('agent.handle',), status='needs_information')),
    'pending_then_question': (Case('Điều kiện tốt nghiệp là gì?', pending=True),
                              # The open draft stays on the page (pending_draft), so a typed "hủy" next still names it (T-X-04).
                              Outcome(('agent.handle', 'select_skills', 'service.answer'), (QA, 'pending_draft'), True, True, status='done')),
    'pending_then_manager': (Case('Quản lý dự án của tôi', pending=True),
                             Outcome(('agent.handle',), ('builtin_manager:projects', 'builtin_skill:study-projects', 'pending_draft'),
                                     True, True, status='needs_information')),
    # Keyword managers and forms run before the intent model.
    'manager_projects': (Case('Quản lý dự án của tôi'),
                         Outcome((), ('builtin_manager:projects', 'builtin_skill:study-projects'), True,
                                 status='needs_information')),
    'manager_skills': (Case('Liệt kê các skill đang bật'),
                       Outcome((), ('builtin_manager:skills', 'builtin_skill:custom-skills'), True,
                               status='needs_information')),
    'manager_connections': (Case('Kiểm tra kết nối Google Calendar'),
                            Outcome((), ('builtin_manager:connections', 'builtin_skill:connections'), True,
                                    status='needs_information')),
    'form_grade_review': (Case('Soạn đơn xin phúc tra điểm'),
                          Outcome((), ('student_request_form:grade_review', 'builtin_skill:student-requests'), True,
                                  status='needs_information')),
    'form_generic_email': (Case('Soạn email gửi thầy cô'),
                           Outcome((), ('student_request_form:', 'builtin_skill:student-requests'), True,
                                   status='needs_information')),
    # Tasks.
    'task': (Case('Thêm lịch học Giải tích thứ 2 lúc 7h', handle='task'),
             Outcome(('agent.handle',), status='needs_information')),
    'task_with_attachment': (Case('Thêm lịch theo ảnh này', handle='task', attachment=True),
                             Outcome(('agent.handle',), (DOC,), status='needs_information')),
    'confirm_without_pending': (Case('chốt', handle='task'), Outcome(('agent.handle',), status='needs_information')),
    'bot_token_refused': (Case('123456789:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA', handle='real'),
                          Outcome((), ('connect_telegram',), status='needs_information')),
    'password_refused': (Case('mật khẩu: abc12345', handle='real'), Outcome((), status='authentication_required')),
    # Advisory: intent model, then the user-skill selector, then regulations Q&A.
    'regulations_question': (Case('Học phí một tín chỉ bao nhiêu?'), Outcome(ADVISORY_CALLS, (QA,), True, status='done')),
    'regulations_with_attachment': (Case('Quy định trong tệp này nói gì?', attachment=True),
                                    Outcome(ADVISORY_CALLS, (QA, DOC), True, status='done')),
    # remember_advisory is called but returns early without a session: nothing is stored.
    # No session: a regulations question in code, nothing to remember (chat_api.answer_without_turn, goal 4 R2).
    'regulations_without_session': (Case('Học phí một tín chỉ bao nhiêu?', session=False),
                                     Outcome(('service.answer',), (QA,), status='done')),
    'nothing_retrieved_404': (Case('xyz không liên quan', retrieved=False), Outcome(ADVISORY_CALLS, http=404)),
    'user_skill_selected': (Case('Lập kế hoạch ôn thi cuối kỳ', selected=True),
                            Outcome(('agent.handle', 'select_skills', 'execute_skills'), (), True, status='done')),
}


@pytest.mark.parametrize('name', sorted(CASES))
def test_dispatch_outcome_is_unchanged(name):
    case, expected = CASES[name]
    assert run(case) == expected


def test_replayed_request_returns_the_stored_answer_without_running_again():
    session_id, request_id = uuid4(), uuid4()
    request = ChatRequest(question='Học phí một tín chỉ bao nhiêu?', session_id=session_id, request_id=request_id)
    answered = reply('Trả lời quy chế')
    answered.retrieval.linear = True
    with patch.object(chat_api, 'require_local_json'), \
         patch.object(chat_api.project_store, 'project_for_session', return_value=None), \
         patch.object(chat_api.agent, 'handle', return_value=None), \
         patch.object(chat_api, 'select_skills', return_value=([], 'test')), \
         patch.object(chat_api.service, 'answer', return_value=answered) as answer:
        first = chat_api.chat(request, None)
        second = chat_api.chat(request, None)
    assert answer.call_count == 1
    assert second.answer == first.answer and second.actions == first.actions

