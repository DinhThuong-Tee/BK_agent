"""Stand-ins for the agent model: ``deciding`` for its steps, ``writing`` for the answer it writes at ``finish``."""
from types import SimpleNamespace
from unittest.mock import patch

from app import chat_store
from app.core.agent import runtime as agent_runtime
from app.core.chat import main_path
from app.core.routing_text import fold
from app.core.tasks.intent_schema import Intent
from app.core.tasks import intents as task_intents
from app.core.tasks import task_agent


def writing(text: str = 'Đã xong.'):
    reply = SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop', message=SimpleNamespace(content=text))])
    model = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs: reply)))
    return patch.object(task_intents, 'OpenAI', lambda **kwargs: model)


def deciding(*steps):
    """The agent model's decisions, one ``(tool, arguments)`` per step, in order (patches ``runtime.decide``)."""
    left = list(steps)

    def decide(context, timeout):
        tool, arguments = left.pop(0)
        return agent_runtime.Decision(tool=tool, arguments=arguments)

    return patch.object(agent_runtime, 'decide', side_effect=decide)


def intent_is(intent):
    """The turn's intent, as code hands it to TaskAgent (main_path.turn_intent, MCP drafts)."""
    return patch.object(task_agent, 'FORCED_INTENT', SimpleNamespace(get=lambda: intent))


def intents_are(intents):
    """``intent_is`` for several turns, one intent each, in order."""
    left = iter(intents)
    return patch.object(task_agent, 'FORCED_INTENT', SimpleNamespace(get=lambda: next(left)))


def typed(agent, request):
    """``agent.handle`` for words that act on waiting work ("chốt", "hủy", "tiếp tục"), handed on as main_path does."""
    intent = main_path.control_intent(request.question, chat_store.get_state(str(request.session_id)))
    if fold(request.question.strip()) in task_intents.RESUME_WORDS:
        intent = Intent(action='resume')
    if intent is None:
        return agent.handle(request)
    with intent_is(intent):
        return agent.handle(request)
