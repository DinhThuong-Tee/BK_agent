"""The skill the app's own keyword rules guess for a new message, as a hint for the agent loop's model (2026-12-25).

With AGENT_MAIN_PATH on, the model alone chooses the skill; on evals/agent/skill_choice.jsonl it missed a few messages
the old chain's rules got right ("Soạn đơn/email:", "Ngắt kết nối …"). The rules cost no model call, so their guess goes
into the first decision's context as ``suggested_skill`` (runtime._loop). It is only a hint: PROTOCOL tells the model to
ignore it when the goal fits another skill, and no rule here opens a card or runs a tool.

No hint (None) where the rules are known to be weak on the main path:
- asking whether something is connected: the ``reminder_channels`` tool answers that, not the connections card;
- a plain question, unless it asks how or where something is done ("… ở đâu", "làm sao …") and names nothing the newer
  tools read (the student, the app, a day, a class, a course code, marks, credits, a project): the rules are older than
  those tools and would send "Lớp 123456 học phòng nào?" or "GPA kỳ này?" to the regulations.
"""
from __future__ import annotations

import re
import unicodedata

from app.core.chat import dispatcher
from app.core.routing_text import command_text, fold
from app.core.skills import bridge as skill_bridge
from app.core.skills.api import Turn
from app.core.tasks import gate as task_gate

HINT_CHARS = 500  # a pasted page is no command; the rules are for short messages
_CONNECTION_CHANGE = re.compile(r"\b(?:ngat|huy|dang xuat|quan ly)\b|^(?:(?:hay|giup|cho|toi|minh|em)\s+)*ket noi\b")
_HOW_OR_WHERE = r"\b(?:ở đâu|chỗ nào|làm sao|thế nào|như nào|ra sao|bằng cách nào|cách|thủ tục|quy định|hướng dẫn)\b"
_READ_BY_TOOLS = (r"\b(?:tôi|mình|em|tui|tớ|bạn|bot|app|ứng dụng|hôm nay|hôm qua|ngày mai|tối nay|sáng mai|chiều nay|"
                  r"tuần này|tuần sau|tháng này|kỳ này|kì này|vừa|lúc nãy|gpa|cpa|điểm|tín chỉ|lớp|phòng|dự án|"
                  r"đang giữ|\d{6}|[a-z]{2,4}\d{4})\b")
_PLAIN = tuple(re.compile(pattern) for pattern in (_HOW_OR_WHERE, _READ_BY_TOOLS))
_FOLDED = tuple(re.compile(fold(pattern)) for pattern in (_HOW_OR_WHERE, _READ_BY_TOOLS))


def _asks_how_or_where(text: str) -> bool:
    lowered = unicodedata.normalize("NFC", text.lower())
    asks, read_by_tools = _FOLDED if fold(text) == lowered else _PLAIN  # folded: typed without diacritics
    return bool(asks.search(lowered)) and not read_by_tools.search(lowered)


def suggested(question: str) -> str | None:
    """The id of the skill the rules guess for ``question``, or None when they have no guess worth telling."""
    question = (question or "").strip()
    if not question or len(question) > HINT_CHARS:
        return None
    hit = dispatcher.first_match(skill_bridge.keyword_routes(), Turn(question=question))
    if hit is not None:
        found = hit[1]
        if (found.skill_id == "connections" and found.label != "mailbox"
                and not _CONNECTION_CHANGE.search(command_text(question))):
            return None
        return found.skill_id
    if task_gate.plain_question(question) and _asks_how_or_where(question):
        return "student-qa"
    return None
