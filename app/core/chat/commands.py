"""The one fixed chat command: «/hoi <câu hỏi>» answers from the school's regulations, with sources, in code, never
through the intent model or the agent loop.

Owner, 2026-12-11: every other slash command (/lich, /dangky, /huylop, /tkb, /homnay, /chiduong, /tiendo, /don,
/ketnoi, /model, /trogiup, /skill) is gone; those tasks are asked for in plain words (agent loop, keyword routes) or
on the app's pages. A message that only looks like a slash ("/v1/…", "/lich 7h") is left to the chat.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.routing_text import fold


@dataclass(frozen=True, slots=True)
class Command:
    name: str
    usage: str
    summary: str
    skill_id: str | None


COMMANDS = (
    Command("hoi", "/hoi <câu hỏi>", "tra quy chế và văn bản của Trường, có trích nguồn", "student-qa"),
)
BY_NAME = {command.name: command for command in COMMANDS}

_COMMAND = re.compile(r"^/([^\s/]{2,20})(?:\s+(.*))?$", re.DOTALL)


def parse(question: str) -> tuple[str, str] | None:
    """(command name, its argument text) for a registered command; else None."""
    match = _COMMAND.match(question.strip())
    if not match:
        return None
    command = BY_NAME.get(re.sub(r"[-_]", "", fold(match[1])))
    return (command.name, (match[2] or "").strip()) if command else None


def run(name: str, args: str) -> str:
    """The question /hoi answers from the regulations ("" when none was written)."""
    if name != "hoi":
        raise ValueError(name)
    return args or ""
