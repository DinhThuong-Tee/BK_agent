"""Golden copies of the list of task actions and of the HTTP route set (docs/lich_su/improvement_plan.md, Phase 0).

To regenerate after a deliberate change, run this file with ``UPDATE_GOLDEN=1``, inspect ``git diff tests/golden`` and
say why it changed in the commit message.
"""
from __future__ import annotations

import json
import os
from pathlib import Path


GOLDEN = Path(__file__).resolve().parents[1] / 'golden'


def check(name: str, actual: str) -> None:
    path = GOLDEN / name
    if os.environ.get('UPDATE_GOLDEN') == '1':
        path.parent.mkdir(exist_ok=True)
        path.write_text(actual, encoding='utf-8', newline='\n')
    assert path.exists(), f'{path} is missing; run with UPDATE_GOLDEN=1 once'
    assert actual == path.read_text(encoding='utf-8'), f'{name} changed; see the module docstring'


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
