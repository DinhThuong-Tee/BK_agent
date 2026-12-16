"""Keyword routes: listing and managing the app's skills/plugins from the chat.

Moved from builtin_skills.management_skill (second and last rules); measured by evals/routing/*.jsonl.
"""
from __future__ import annotations

import re

from app.core.chat.dispatcher import manager_reply
from app.core.routing_text import command_text, looks_like_question
from app.core.skills.api import Match, Turn

SKILL_WORD = r"(?:skills?|plugins?|extensions?|tien ich mo rong)"
MANAGE = r"\b(?:quan ly|danh sach|liet ke|tai len|upload|cai|them|xem|bat|tat|xoa|go)\b"
# "skill mềm/cứng" is a personal ability, never an app skill (F118).
SOFT_SKILL = r"\b(?:skills?|ky nang) (?:mem|cung)\b"
# A listing question must say it is about this app: "những skill nào" alone is also asked about careers (F118).
APP_CUE = r"\b(?:app|ung dung|he thong|copilot|dang bat|da cai|da tai|dang cai|cua (?:toi|minh|em))\b"


def match_listing(turn: Turn) -> Match | None:
    """Which skills/plugins the app has: about the app, even worded as a question."""
    value = command_text(turn.question)
    if re.search(SOFT_SKILL, value) or not re.search(APP_CUE, value):
        return None
    if re.search(r"\b(?:nhung|cac) " + SKILL_WORD + r"\b|\b" + SKILL_WORD + r" (?:nao|dang bat|da cai|da tai)\b", value):
        return Match("custom-skills", "skills")
    return None


def match_management(turn: Turn) -> Match | None:
    """A command on skills. "kỹ năng" also means soft skills, so it needs an ownership cue."""
    if looks_like_question(turn.question):
        return None
    value = command_text(turn.question)
    if re.search(SOFT_SKILL, value):
        return None
    if re.search(r"\b" + SKILL_WORD + r"\b", value) and re.search(MANAGE, value):
        return Match("custom-skills", "skills")
    if re.search(r"\bky nang\b", value) and re.search(r"\b(?:cua toi|cua minh|da tai|tai len|dang bat)\b", value):
        return Match("custom-skills", "skills")
    return None


# "Tắt skill on-thi", "bật plugin tom-tat nhé": one named skill, on or off, in the chat (T-CS-05).
TOGGLE = re.compile(r"^(?:(?:hay|giup (?:toi|minh|em)|cho (?:toi|minh|em))\s+)*(bat|tat)(?: lai)? " + SKILL_WORD
                    + r" ([a-z][a-z0-9-]{2,49})(?: (?:giup (?:toi|minh|em)|nhe|nha|di))*$")


def respond(turn: Turn, found: Match):
    toggle = TOGGLE.match(command_text(turn.question))
    if toggle:
        return toggle_reply(toggle[2], toggle[1] == "bat")
    return manager_reply("skills", "custom-skills")


def toggle_reply(skill_id: str, enabled: bool):
    """Same as the Skills page switch (PATCH /v1/skills/{id}); built-in skills have no switch."""
    from app.core.tasks.helpers import reply
    from app.skill_runtime.custom_skills import skills
    tag = [{"type": "builtin_skill", "skill_id": "custom-skills"}]
    status = skills.skill_status(skill_id)
    if status == "builtin" or skills.is_bundled(skill_id):
        return reply(f"`{skill_id}` là skill tích hợp sẵn, luôn bật; không tắt được.", "needs_information", tag)
    if status == "missing" or not skills.set_skill_enabled(skill_id, enabled):
        return reply(f"Không có skill `{skill_id}`. Nhắn “Quản lý skill” để xem các skill đã cài.", "needs_information", tag)
    return reply(f"Đã {'bật' if enabled else 'tắt'} skill `{skill_id}`.", "done", tag)
