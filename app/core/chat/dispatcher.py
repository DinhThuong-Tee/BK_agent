"""Running the skills' keyword routes for a chat message (Stage.KEYWORD of app/core/skills/api.py).

The composition layer (app/core/chat/api.py) passes the routes in, sorted by (stage, order), from
skills/registry.py; this module never imports skills. The steps every route shares (claiming the receipt,
reminding about a pending draft, writing history) stay in chat_api, written once for all routes.
"""
from __future__ import annotations

from typing import Iterable

from app.core.skills.api import Match, Route, Turn
from app.core.tasks.helpers import reply

MANAGER_NAMES = {"skills": "skills", "projects": "dự án học tập", "connections": "kết nối"}


def first_match(routes: Iterable[Route], turn: Turn) -> tuple[Route, Match] | None:
    """The first route (in the given order) whose matcher claims the message."""
    for route in routes:
        match = route.match(turn)
        if match is not None:
            return route, match
    return None


def keyword_label(routes: Iterable[Route], text: str) -> str | None:
    """The eval label of the keyword route that claims ``text`` (scripts/eval_routing_keywords.py)."""
    hit = first_match(routes, Turn(question=text))
    return hit[1].label if hit else None


def manager_reply(manager: str, skill_id: str):
    """The in-chat manager card for projects, skills or connections."""
    return reply(
        f"Mình đã chọn skill quản lý {MANAGER_NAMES[manager]}. Bạn có thể thao tác ngay trong cuộc trò chuyện.",
        "needs_information",
        [{"type": "builtin_manager", "manager": manager}, {"type": "builtin_skill", "skill_id": skill_id}],
    )
