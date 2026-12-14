"""Golden copies of the intent system prompt and of the HTTP route set (docs/improvement_plan.md, Phase 0).

The skill-layer rewrite assembles the intent prompt's action list from each skill's ``prompt_line`` and lets each
skill own its router. Neither change may alter what the model sees or which endpoints exist, unless that is the
point of the commit.

To regenerate after a deliberate change, run this file with ``UPDATE_GOLDEN=1``:
- inspect ``git diff tests/golden``;
- say why the prompt or routes changed in the commit message;
- a prompt change can only be judged with a paid eval, so it needs the owner's approval.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from app.core.tasks import intents as task_intents
from app.core.clock import LOCAL_TZ

GOLDEN = Path(__file__).resolve().parents[1] / 'golden'
NOW = datetime(2026, 11, 17, 9, 30, tzinfo=LOCAL_TZ)


def check(name: str, actual: str) -> None:
    path = GOLDEN / name
    if os.environ.get('UPDATE_GOLDEN') == '1':
        path.parent.mkdir(exist_ok=True)
        path.write_text(actual, encoding='utf-8', newline='\n')
    assert path.exists(), f'{path} is missing; run with UPDATE_GOLDEN=1 once'
    assert actual == path.read_text(encoding='utf-8'), f'{name} changed; see the module docstring'


def rendered_intent_prompt(monkeypatch) -> str:
    sent = []

    class FakeCompletions:
        def create(self, **kwargs):
            sent.append(kwargs['messages'])
            message = SimpleNamespace(content='{"action": "advisory"}')
            return SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop', message=message)])

    class FakeOpenAI:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(task_intents, 'OpenAI', FakeOpenAI)
    task_intents.semantic_extract('Học phí bao nhiêu', {'pending': None, 'history': [], 'listed': []}, NOW)
    assert len(sent) == 1
    return sent[0][0]['content']


def test_intent_system_prompt_is_unchanged(monkeypatch):
    check('intent_system_prompt.txt', rendered_intent_prompt(monkeypatch))


def test_intent_action_list_is_unchanged():
    from app.core.skills import bridge as skill_bridge
    actions = sorted(skill_bridge.intent_actions())
    check('intent_actions.json', json.dumps(actions, ensure_ascii=False, indent=1) + '\n')


def route_lines(routes, prefix='') -> list[str]:
    lines = []
    for route in routes:
        path = getattr(route, 'path', None)
        inner = getattr(route, 'original_router', None)  # FastAPI 0.150 keeps include_router() lazily
        if path is None and inner is not None:
            nested = getattr(getattr(route, 'include_context', None), 'prefix', '') or ''
            lines += route_lines(inner.routes, prefix + nested)
            continue
        methods = sorted(getattr(route, 'methods', None) or ['MOUNT'])
        lines += [f'{method} {prefix}{path}' for method in methods if method != 'HEAD']
    return lines


def test_route_set_is_unchanged():
    from app.main import app
    lines = sorted(set(route_lines(app.routes)))
    check('routes.txt', '\n'.join(lines) + '\n')
