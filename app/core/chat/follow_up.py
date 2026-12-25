"""Follow-up questions ("Còn K67 thì sao?") borrow the topic of the previous regulations question.

Rules only, no model call. A follow-up is short and either opens with "còn / vậy / thế", asks
"… thì sao / thì thế nào", or points back with "đó / ấy / như vậy / trường hợp đó". Measured by
tests/student_qa/test_student_qa_follow_up.py.
"""
from __future__ import annotations

import re

from app.core.routing_text import fold, rule_text

MAX_WORDS = 14

# Openers read on the original text when it has diacritics: folded "thế" is also "thẻ" (card),
# folded "còn" is also "con" (child, "con dấu"). Questions typed without diacritics use the folded form.
# "Thế nào là …" and "Còn bao nhiêu/mấy …" open a new question, not a follow-up (skills review #8).
_OPENERS = re.compile(r"^(?:còn(?!\w)(?!\s+(?:bao|mấy)(?!\w))|vậy|thế(?!\w)(?!\s+nào\s+là(?!\w))|nhưng|nếu vậy|nếu thế)(?!\w)")
_OPENERS_FOLDED = re.compile(r"^(?:con\b(?!\s+(?:bao|may)\b)|vay|the con|the thi|neu vay|neu the)\b")
# "… thì sao / thì bao nhiêu" alone marks a follow-up only in a short question: "Học phí học lại thì bao nhiêu?"
# names its own topic (#8).
ASKS_BACK_WORDS = 5
# Folded text (no diacritics, see app/core/routing_text.py).
_ASKS_BACK = re.compile(r"\bthi (?:sao|the nao|lam sao|co duoc khong|co khong|bao nhieu)\b")
_POINTS_BACK = re.compile(r"\b(?:truong hop (?:do|nay|tren)|cai do|viec do|thu tuc do|nhu vay|nhu tren|o tren|"
                          r"vua roi|vua noi|vua hoi|ben tren|cung vay)\b")
# Pronouns read on the original text: folded "đó"/"nó" would collide with "do" (because) and "nợ" (debt).
_PRONOUNS = re.compile(r"(?<!\w)(?:đó|ấy|nó)(?!\w)", re.IGNORECASE)
# What is left of "Còn K67 thì sao?" says nothing to search for: the follow-up's own words and a cohort.
_EMPTY = re.compile(r"^(?:con|vay|the|nhung|neu|thi|sao|nao|nhu|la|gi|khoa|k?\d{2}|a|em|minh|ban|nhi|ha|nua|voi|cung|"
                    r"do|ay|no|nay|tren|truong|hop|bao|nhieu|duoc|khong|co)$")


def names_nothing(question: str) -> bool:
    """A follow-up with no words of its own to search for ("Còn K67 thì sao?", not "Còn học phí K67 thì sao?")."""
    return all(_EMPTY.match(word) for word in re.sub(r"[^\w\s]", " ", rule_text(question)).split())


def is_follow_up(question: str) -> bool:
    folded = re.sub(r"[^\w\s]", " ", rule_text(question))
    words = folded.split()
    if not words or len(words) > MAX_WORDS:
        return False
    text = " ".join(words)
    original = " ".join(question.lower().split())
    unaccented = fold(original) == original
    opens = _OPENERS_FOLDED.search(text) if unaccented else _OPENERS.search(original)
    asks_back = len(words) <= ASKS_BACK_WORDS and _ASKS_BACK.search(text)
    return bool(opens or asks_back or _POINTS_BACK.search(text) or _PRONOUNS.search(question))


def previous_for(question: str, previous_topic: str | None) -> str | None:
    """The earlier topic this question continues, or None when it starts a new topic.

    The stored topic (agent/read_cache.py ``topic``) stays the last standalone question, so "Còn K67 thì sao?"
    followed by "Còn K66 thì sao?" both stay anchored to it instead of growing a chain.
    """
    if not previous_topic or not previous_topic.strip() or not is_follow_up(question):
        return None
    return previous_topic.strip()[:1000]
