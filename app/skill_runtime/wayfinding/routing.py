"""Keyword route of the wayfinding skill (bước W4 của docs/wayfinding_plan.md): a plain message asking the way to a
building or room runs /chiduong without the intent model (decision 6: the skill stays out of the intent prompt).

Claimed only when the message asks for the way (``chỉ đường``, ``đường (đi) đến``, ``đi đến … thế nào``, ``làm sao
(để) đến``, ``từ A đi sang B``) and the destination is a place the skill knows. «X ở đâu?» stays with the regulations
Q&A (decision 5), so ``ở đâu`` alone never matches. Measured by evals/routing/*.jsonl (label ``wayfinding``).
"""
from __future__ import annotations

import re

from app.core.routing_text import command_text
from app.core.skills.api import Match, Turn
from app.core.tasks.helpers import reply

# «chỉ đường dẫn», «đường link»: a link to a page, not the way somewhere.
NOT_THE_WAY = re.compile(r"\b(?:chi duong dan|duong dan|duong link|duong truyen|duong day|duong cong|duong loi)\b")
EXPLICIT = re.compile(r"\bchi (?:duong|dan duong|loi)\b")
WAY_TO = re.compile(r"\b(?:duong (?:di )?(?:den|toi|sang|ra|vao|qua)|(?:lam sao|lam the nao|cach) (?:de )?(?:di |chay )?(?:den|toi|sang|ra|vao|qua)"
                    r"|di (?:bo )?(?:den|toi|sang|ra|vao|qua)\b.*\b(?:the nao|nhu the nao|nhu nao|ntn|kieu gi|duong nao|loi nao"
                    r"|huong nao|bang cach nao|ra sao|mat bao lau|bao xa|xa khong))\b")
FROM_TO = re.compile(r"\btu\b.+\b(?:di|chay|sang|qua|ra)\b.*\b(?:den|toi|sang|qua)\b"
                     r"|\b(?:duong di|di bo|di|chay) tu\b.+\b(?:den|toi|sang)\b"
                     r"|\btu\b.+\b(?:den|toi|sang|qua)\b.*\b(?:di|duong)\b.*\b(?:the nao|nhu the nao|nhu nao|ntn|kieu gi|nao|bao xa|bao lau)\b")


def destination(question: str):
    """The place a message asks the way to, or None (only places of the school, gates and named landmarks); True for
    «lớp tiếp theo» (the room of the next saved class)."""
    from mcp_servers.services.wayfinding import directions, next_class, places
    if next_class.PHRASE.search(question):
        return True
    target, _ = directions.split(question)
    found = places.find(target)
    if found is None:
        return None
    place = found.place
    return found if place.campus or place.kind == "gate" or not place.code else None


def match(turn: Turn) -> Match | None:
    value = command_text(turn.question)
    if NOT_THE_WAY.search(value) or turn.has_attachment:
        return None
    if EXPLICIT.search(value):
        return Match("wayfinding", "wayfinding")
    if (WAY_TO.search(value) or FROM_TO.search(value)) and destination(turn.question) is not None:
        return Match("wayfinding", "wayfinding")
    return None


def respond(turn: Turn, found: Match):
    from mcp_servers.services.wayfinding import directions
    return reply(*directions.answer(turn.question))
