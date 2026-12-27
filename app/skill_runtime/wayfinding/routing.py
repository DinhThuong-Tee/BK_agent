"""Keyword route of the wayfinding skill (bước W4 của docs/wayfinding_plan.md): a plain message asking the way to a
building or room runs /chiduong without the intent model (decision 6: the skill stays out of the intent prompt).

Claimed only when the message asks for the way (``chỉ đường``, ``đường (đi) đến``, ``đi đến … thế nào``, ``làm sao
(để) đến``, ``từ A đi sang B``) and the destination is a place the skill knows. «X ở đâu?» stays with the regulations
Q&A (decision 5), so ``ở đâu`` alone never matches. Measured by evals/routing/*.jsonl (label ``wayfinding``).
"""
from __future__ import annotations

import re

from app.core.routing_text import command_text, fold, looks_like_question, starts_with_command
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

# «Tôi (đang đứng) ở …»: where the student is, also a place the map does not know (the tool then says so). Not «em ở K67».
HERE = re.compile(r"^(?:(?:da|vang|u|uh|hien tai|hien|bay gio|gio)\s+)*(?:(?:toi|minh|em|tui|to|con|chau)\s+)?"
                  r"(?:(?:hien tai|hien|dang|vua)\s+)*(?:(?:dung|ngoi)\s+)?o\s+(?!k\s?\d{2}\b)\w")
HERE_WORDS = 14  # longer: a story that only starts with where they are
# What may stand next to a place's name when the message is only that place («từ C7», «trước cổng Parabol ạ»).
BESIDE = set("tu o tai gan canh ben truoc sau trong ngoai ngay dang dung sanh san cong toa nha khu phong tang lau tret "
             "cua phia day nay bach khoa a nhe nha toi minh em".split())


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


def says_where(text: str) -> bool:
    """Whether a message only says where the student stands: the answer to «Bạn đang đứng ở đâu?» («tôi ở bể bơi», «cổng
    Parabol», a house number, a pin). A question, a command or a request for the way that names its own destination is
    not one, nor is a message that merely holds a place's name («mượn sách thư viện»)."""
    from mcp_servers.services.wayfinding import addresses, directions
    if (match(Turn(question=text)) is not None or looks_like_question(text) or starts_with_command(text)
            or all(directions.split(text)) and destination(text) is not None):  # «từ cổng Parabol đến D9»
        return False
    value = command_text(text)
    if HERE.search(value) and len(value.split()) <= HERE_WORDS:
        return True
    return bool(directions.PIN.search(text)) or addresses.parse(text) is not None or _only_a_place(text)


def _only_a_place(text: str) -> bool:
    from mcp_servers.services.wayfinding import places
    found = places.find(text)
    if found is None:
        return False
    words, place = _spaced(text), found.place
    names = sorted((_spaced(name) for name in (place.code, place.name, *place.aliases, *place.units) if name), key=len, reverse=True)
    left = next((words.replace(name, " ", 1) for name in names if name in words), words)
    return all(word in BESIDE or word.isdigit() for word in left.split())


def _spaced(text: str) -> str:
    return f" {' '.join(re.findall(r'[a-z0-9]+', fold(text)))} "


def respond(turn: Turn, found: Match):
    from mcp_servers.services.wayfinding import directions
    return reply(*directions.answer(turn.question))
