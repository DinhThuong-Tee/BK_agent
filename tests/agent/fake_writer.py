"""Stand-ins for the agent model: ``deciding`` for its steps, ``writing`` for the answer it writes at ``finish``."""
from types import SimpleNamespace
from unittest.mock import patch

from app.core.agent import runtime as agent_runtime
from app.core.tasks import intents as task_intents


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
