"""Who the agent is (config/persona.yaml) and the instant small-talk replies.

The system prompt itself is built in ``app/core/agent/system_prompt.py`` from the text in
``app/core/agent/prompt_builder.py`` (after Hermes Agent; docs/system_prompt.md); it reads the name, role and mission
from ``persona()`` here.

``small_talk_kinds`` recognises a message that is only a greeting, "bạn là ai", "bạn làm được gì", thanks or goodbye;
the answer model replies to it (streamed) with ``small_talk_task`` as its system message, from the guidance in
``config/persona.yaml``: no intent model, no skill router, no regulations search, no GraphRAG.
A message with anything else in it ("chào bạn, điều kiện tốt nghiệp là gì?") is not small talk and takes the normal path.
The instant replies keep the name from ``persona.yaml`` even when ``data/SOUL.md`` names the agent otherwise.
"""
from __future__ import annotations

import re
from functools import cache

import yaml

from app.core.persona import personalization
from app.core.routing_text import rule_text
from app.core.settings import ROOT

PERSONA_FILE = ROOT / "config" / "persona.yaml"

# A small-talk message is short; a longer one carries a real request.
MAX_SMALL_TALK_CHARS = 80


@cache
def persona() -> dict:
    return yaml.safe_load(PERSONA_FILE.read_text(encoding="utf-8")) or {}


_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def fill(text: str, **values: str) -> str:
    """Put ``values`` into the ``{key}`` slots of ``text`` in one pass.

    Not str.format: persona.yaml may hold braces of its own, and an unknown ``{key}`` stays as written. One pass means
    an inserted value is never read again."""
    return _PLACEHOLDER.sub(lambda found: values.get(found[1], found[0]), text)


# --- Small talk ------------------------------------------------------------------------------------------------------
# Patterns over rule_text() output (lower case, no diacritics, chat abbreviations expanded), each matching one whole
# phrase. A message is small talk when it is made only of these phrases and filler words.
_ADDRESS = r"(?:ban|cau|em|anh|chi|ad|admin|bot|agent|tro ly|thuong agent|bk agent|bk copilot)"
_PHRASES = {
    "greeting": rf"(?:(?:xin )?chao|hel+[oeu]+|he lo|hi+|hey+|alo+|yo)(?: {_ADDRESS})?"
                r"(?: (?:buoi )?(?:sang|trua|chieu|toi)| ngay moi)?|good (?:morning|afternoon|evening)",
    "wellbeing": rf"(?:{_ADDRESS} )?(?:co )?(?:khoe|on|vui) (?:khong|ko|k)|"
                 r"(?:hom nay )?(?:ban|cau) the nao(?: roi)?|how are you",
    "identity": rf"(?:ban|may|em|cau) (?:la|ten la|ten) (?:ai|gi)|ten (?:cua )?ban (?:la )?gi|"
                rf"gioi thieu (?:ve )?(?:ban than|ban|chut)(?: (?:di|cho minh|cho toi|cho em))?|who are you|what are you|"
                r"ai (?:day|vay|the)",
    "capabilities": r"(?:ban|may|cau) (?:co the |biet )?(?:lam|giup|ho tro)(?: duoc)?(?: (?:minh|toi|em))? "
                    r"(?:nhung )?(?:gi|viec gi)(?: (?:cho|giup) (?:minh|toi|em))?|"
                    r"(?:ban|may) co (?:nhung )?(?:ky nang|tinh nang|chuc nang) gi|what can you do|help",
    "thanks": r"(?:cam on|cam ta|thanks?(?: you)?|tks|thx|ty)(?: (?:ban|nhieu|nhe|nha|a|ad|bot))*",
    "bye": r"tam biet|bye+(?: bye)?|goodbye|hen gap lai|good night|chuc ngu ngon",
}
_FILLER = r"(?:oi|a|nhe|nha|ha|vay|the|day|nhi|ne|ok|okay|hi hi|ha ha|he he|hihi+|haha+|hehe+)"  # punctuation and emoji are removed before matching
# Each phrase must end at a word boundary, so "hi" does not take the start of "hieu".
_PHRASE = re.compile("|".join(f"(?P<{kind}>(?:{pattern})(?= |$))" for kind, pattern in _PHRASES.items()))
_FILLER_WORD = re.compile(_FILLER + r"(?= |$)")


def small_talk_kinds(text: str) -> list[str] | None:
    """The kinds of small talk in ``text`` in order, or None when the message holds anything else."""
    raw = (text or "").strip()
    if not raw or len(raw) > MAX_SMALL_TALK_CHARS or raw.startswith("/"):
        return None
    # "cháo" (porridge) folds to "chao" like "chào": keep it apart before folding.
    words = re.sub(r"[^\w\s]", " ", rule_text(re.sub(r"(?i)cháo", "chaosoup", raw)))
    words = re.sub(r"\s+", " ", words).strip()
    kinds: list[str] = []
    position = 0
    while position < len(words):
        if words[position] == " ":
            position += 1
            continue
        found = _PHRASE.match(words, position) or _FILLER_WORD.match(words, position)
        if not found:
            return None
        if found.lastgroup and found.lastgroup not in kinds:
            kinds.append(found.lastgroup)
        position = found.end()
    return kinds or None


def small_talk_task(kinds: list[str]) -> str:
    """The task block for the model that answers a small-talk message (owner, 2026-12-03: the model writes it, streamed,
    instead of a fixed template), from the guidance in ``config/persona.yaml``."""
    data = persona()
    guide = data.get("small_talk") or {}
    parts = [guide["thanks"]] if "thanks" in kinds else []
    if "identity" in kinds or "capabilities" in kinds:
        parts.append(guide["identity"])   # "chào bạn, bạn là ai" gets the introduction, not two greetings
    elif "greeting" in kinds:
        parts.append(guide["greeting"])
    if "wellbeing" in kinds:
        parts.append(guide["wellbeing"])
    if "bye" in kinds:
        parts.append(guide["bye"])
    text = "\n".join([guide["task"], *(f"- {part}" for part in parts)])
    return fill(text, name=data["name"], role=data["role"], mission=data["mission"], you=personalization.addressee()).strip()
