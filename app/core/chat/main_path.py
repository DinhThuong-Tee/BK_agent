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
- an ``mcp_call`` card's button (``request.mcp_call``) continues the run that waits on that call, which runs it only
  when the id and nonce match (agent/calls.py); a card whose run has moved on only says so;
- anything else starts a new run.
A chat without a session or a request id, or one waiting for a Telegram ID or holding work whose outcome is unknown,
keeps the old chain: those states are read by the intent model's own rules.
"""
from __future__ import annotations

from app.core.agent import calls as agent_calls
from app.core.agent import tools as agent_tools
from app.core.routing_text import fold
from app.core.tasks import intents as task_intents
from app.core.tasks.intent_schema import Intent
from app.core.tasks.task_agent import FORCED_INTENT

# States the old chain's intent rules answer (a Telegram ID typed as a number, a task that may have run).
OLD_CHAIN_STATE = ("awaiting_telegram_id", "calendar_saved_waiting_telegram", "uncertain_task")
PENDING_REMINDER = "\n\nBạn vẫn còn một bản nháp đang chờ; hãy quay lại xem trước khi xác nhận."


def takes(request, state: dict) -> bool:
    """Whether this message runs on the main path."""
    return (agent_tools.main_path() and bool(request.session_id) and bool(request.request_id)
            and not any(state.get(key) for key in OLD_CHAIN_STATE))


CLOSED_CALL = 'Thẻ duyệt lời gọi này đã đóng (cuộc trò chuyện đã sang việc khác), nên không có gì được gọi.'


def turn_intent(question: str, state: dict, call_answer=None) -> Intent:
    """The turn's intent, in code: no model reads the message before the agent loop does."""
    run = state.get('agent_run') or {}
    pending = state.get('pending') or {}
    if call_answer is not None:  # before "chốt": the card's «Cho phép một lần» is not the waiting draft's
        if run.get('status') == 'awaiting_call' and (run.get('call') or {}).get('id') == str(call_answer.call_id):
            return Intent(action='agent_run', continuation=True, query=question)
        return Intent(action='clarify', clarification=CLOSED_CALL)
    if fold(question.strip()) in task_intents.RESUME_WORDS:
        return Intent(action='resume')
    if not pending and run.get('status') == 'needs_information':
        return Intent(action='agent_run', continuation=True, query=question)  # answers the run's own question
    control = task_intents.explicit_control(question)
    if pending and control in {'confirm', 'cancel'}:
        return Intent(action=control)
    if pending and control == 'ambiguous':
        return Intent(action='clarify', clarification='Bạn muốn xác nhận hay dừng tác vụ?')
    open_draft = (run.get('status') == 'drafted' and pending.get('id') == run.get('pending_id')
                  and not pending.get('confirmed'))
    return Intent(action='agent_run', query=question, continuation=True if open_draft else None)


def answer(request, state: dict, agent):
    """The turn's answer from the agent loop, through ``agent.handle`` (chat_api.agent, so its patches apply)."""
    token = FORCED_INTENT.set(turn_intent(request.question, state, request.mcp_call))
    answered = agent_calls.ANSWER.set(request.mcp_call.model_dump(mode='json') if request.mcp_call else None)
    try:
        result = agent.handle(request)
    finally:
        agent_calls.ANSWER.reset(answered)
        FORCED_INTENT.reset(token)
    actions = result.actions
    if (any(action.get('type') == 'pending_draft' for action in actions)
            and not any(action.get('type') == 'confirm_draft' for action in actions)):
        result.answer += PENDING_REMINDER  # an answer in between: the waiting draft is still there (T-X-04)
    if request.attachment_id and not any(action.get('skill_id') == 'document-reader' for action in actions):
        actions.append({'type': 'builtin_skill', 'skill_id': 'document-reader'})
    return result
