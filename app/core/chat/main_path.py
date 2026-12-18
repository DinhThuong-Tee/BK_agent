"""The agent loop as the chat's main path (AGENT_MAIN_PATH; docs/agent_main_path_plan.md 5e).

With the flag on, ``chat()`` keeps its shortcuts in code (a password refused, the /hoi command, a project
chat, small talk) and hands every other message to the agent loop, instead of the keyword routes, the intent model,
the user-skill selector and the regulations default. The model chooses the skill from its description and the loop
runs its tools; the old chain is not removed and still runs with the flag off.

The turn goes through ``TaskAgent.handle`` with the intent built here in code (``FORCED_INTENT``), so the request id
is claimed once, the attachment is read, the history is kept and a draft is stamped exactly as before, and no intent model is called:
- "tiếp tục" resumes the held work; "chốt" / "hủy" typed while a draft waits confirm or cancel it (the buttons send
  ``control`` and never get here as words);
- while the run asked the student something (``needs_information``), the message answers it: the run goes on;
- while the run's own draft waits, the message continues that run ("thêm 1 buổi nữa"); the draft stays unless the
  run drafts a new one;
- an ``ask_user`` card's Gửi / «Bỏ qua» (``request.ask_user``, already checked by chat/api.py) continues the run that
  asked, with the answer in ``questions.ANSWER`` (agent/questions.py); while a card waits, any typed message (even
  "tiếp tục") goes to that run as the answer;
- an ``mcp_call`` card's button (``request.mcp_call``) continues the run that waits on that call, which runs it only
  when the id and nonce match (agent/calls.py); a card whose run has moved on only says so;
- while the chat waits for a Telegram ID (a calendar saved before Telegram was connected), a typed ID pairs it;
- while work whose outcome is unknown is held (``uncertain_task``), "hủy" stops tracking it and "chốt" says to check
  the target app first (TaskAgent.execute), as "tiếp tục" does;
- anything else starts a new run (a waiting Telegram ID and an uncertain task stay in the state).
A chat without a session or a request id keeps the old chain.
"""
from __future__ import annotations

from app.core.agent import calls as agent_calls
from app.core.agent import questions as agent_questions
from app.core.agent import tools as agent_tools
from app.core.routing_text import fold
from app.core.tasks import intents as task_intents
from app.core.tasks.intent_schema import Intent
from app.core.tasks.task_agent import FORCED_INTENT

PENDING_REMINDER = "\n\nBạn vẫn còn một bản nháp đang chờ; hãy quay lại xem trước khi xác nhận."


def takes(request, state: dict) -> bool:
    """Whether this message runs on the main path."""
    return agent_tools.main_path() and bool(request.session_id) and bool(request.request_id)


CLOSED_CALL = 'Thẻ duyệt lời gọi này đã đóng (cuộc trò chuyện đã sang việc khác), nên không có gì được gọi.'


def control_intent(question: str, state: dict) -> Intent | None:
    """A typed "chốt" / "hủy" for what waits (a draft, or work whose outcome is unknown), or None when nothing it
    could act on waits. Also the project chat's (app/core/chat/api.py): there None leaves the message to the advisor."""
    pending = state.get('pending') or {}
    control = task_intents.explicit_control(question)
    if not control or not (pending or state.get('uncertain_task')):
        return None
    if control == 'ambiguous':
        return Intent(action='clarify', clarification='Bạn muốn xác nhận hay dừng tác vụ?')
    return Intent(action=control)


CLOSED_QUESTION = 'Câu hỏi này đã đóng (cuộc trò chuyện đã sang việc khác), nên câu trả lời không được dùng.'


def turn_intent(question: str, state: dict, call_answer=None, question_answer=None) -> Intent:
    """The turn's intent, in code: no model reads the message before the agent loop does."""
    run = state.get('agent_run') or {}
    pending = state.get('pending') or {}
    card = agent_questions.waiting(state)
    if question_answer is not None:  # a question card's answer goes to the run that asked, or nowhere
        if card is not None and card['id'] == str(question_answer.question_id):
            return Intent(action='agent_run', continuation=True, query=question)
        return Intent(action='clarify', clarification=CLOSED_QUESTION)
    if card is not None and call_answer is None and not pending:
        return Intent(action='agent_run', continuation=True, query=question)  # typed instead of the card: the answer
    if call_answer is not None:  # before "chốt": the card's «Cho phép một lần» is not the waiting draft's
        if run.get('status') == 'awaiting_call' and (run.get('call') or {}).get('id') == str(call_answer.call_id):
            return Intent(action='agent_run', continuation=True, query=question)
        return Intent(action='clarify', clarification=CLOSED_CALL)
    if fold(question.strip()) in task_intents.RESUME_WORDS:
        return Intent(action='resume')
    if state.get('awaiting_telegram_id') and task_intents.telegram_id(question) is not None:
        return Intent(action='telegram_pair', telegram_user_id=task_intents.telegram_id(question))
    control = control_intent(question, state)
    if not pending and state.get('uncertain_task') and control is not None and control.action == 'cancel':
        return control  # "hủy" ends the wait even while a run asks something (TaskAgent.execute, review F020)
    if not pending and run.get('status') == 'needs_information':
        return Intent(action='agent_run', continuation=True, query=question)  # answers the run's own question
    if control is not None:
        return control
    open_draft = (run.get('status') == 'drafted' and pending.get('id') == run.get('pending_id')
                  and not pending.get('confirmed'))
    return Intent(action='agent_run', query=question, continuation=True if open_draft else None)


def answer(request, state: dict, agent):
    """The turn's answer from the agent loop, through ``agent.handle`` (chat_api.agent, so its patches apply)."""
    token = FORCED_INTENT.set(turn_intent(request.question, state, request.mcp_call, request.ask_user))
    answered = agent_calls.ANSWER.set(request.mcp_call.model_dump(mode='json') if request.mcp_call else None)
    replied = agent_questions.ANSWER.set(request.ask_user.model_dump(mode='json') if request.ask_user else None)
    try:
        result = agent.handle(request)
    finally:
        agent_questions.ANSWER.reset(replied)
        agent_calls.ANSWER.reset(answered)
        FORCED_INTENT.reset(token)
    actions = result.actions
    if (any(action.get('type') == 'pending_draft' for action in actions)
            and not any(action.get('type') == 'confirm_draft' for action in actions)):
        result.answer += PENDING_REMINDER  # an answer in between: the waiting draft is still there (T-X-04)
    if request.attachment_id and not any(action.get('skill_id') == 'document-reader' for action in actions):
        actions.append({'type': 'builtin_skill', 'skill_id': 'document-reader'})
    return result
