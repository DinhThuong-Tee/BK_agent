"""Keyword route: managing the student's own study projects from the chat.

Moved from builtin_skills.management_skill (third rule); measured by evals/routing/*.jsonl.
"""
from __future__ import annotations

import re

from app.core.chat.dispatcher import manager_reply
from app.core.routing_text import command_text, looks_like_question
from app.core.skills.api import Match, Turn

PROJECT = r"(?:du an|projects?|workspaces?|khong gian hoc tap)"
VERB = (r"^(?:(?:hay|vui long|giup (?:toi|minh|em)|cho (?:toi|minh|em)|toi muon|minh muon|nho(?: (?:ban|anh|chi))?)\s+)*"
        r"(?:tao|lap|mo|quan ly|liet ke|xem|xoa|doi ten|them|tai len|upload|bat|tat|go)\b"
        r"(?:\s+(?:mot|cac|nhung|danh sach|lai))?\s+")


def match(turn: Turn) -> Match | None:
    """The student's own study projects, not research projects in general."""
    if looks_like_question(turn.question):
        return None
    value = command_text(turn.question)
    if (re.search(VERB + PROJECT, value)
            or re.search(r"\b(?:du an|projects?)\s+(?:hoc tap|cua toi|cua minh|moi)\b", value)
            # "Upload file slide chương 3 vào project Mạng máy tính": a document into one of the projects.
            or re.search(r"^(?:(?:hay|giup (?:toi|minh|em)|cho (?:toi|minh|em))\s+)*(?:upload|tai len|them|dua|day)\b"
                         r".{0,80}\bvao (?:du an|projects?)\b", value)
            or re.fullmatch(r"(?:danh sach|cac) " + PROJECT + r"(?: cua toi| cua minh)?", value)):
        return Match("study-projects", "projects")
    return None


def respond(turn: Turn, found: Match):
    return manager_reply("projects", "study-projects")
