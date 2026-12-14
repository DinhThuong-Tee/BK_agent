"""Web addresses in text, and the link policy for model-written answers (review F026).

An answer written by a model carries the addresses of the sources it was written from (ChatResponse.links); the
chat makes only those clickable and shows any other address as plain text, so a link planted in an attached file
or a corpus page, or made up by the model, cannot be clicked. The browser compares addresses after normalising
them (scheme and host lowercase, no fragment, no trailing slash): web/src/chat/Markdown.tsx.
"""
from __future__ import annotations

import re

# "]" ends an address: a passage header ends "| Trang: <url>]", and without this the header's own link was never
# restored (review F091).
# Balanced parentheses belong to the address: official form files are named "…(NEW).doc" or "…(kèm Quy chế ĐT).pdf",
# while an unmatched ")" still ends it ("(xem https://…)" or the close of "[nhãn](https://…)").
_CHAR = r"[^\s<>()\[\]\"'|]"
_PAREN = r"\(" + _CHAR + r"*\)"
URL = re.compile(r"https?://(?:" + _CHAR + "|" + _PAREN + r")*(?:[^\s<>()\[\]\"'|.,;:!?]|" + _PAREN + ")")

# At most this many source addresses travel with one answer (a regulations context holds a few dozen).
MAX_SOURCE_LINKS = 200


def source_links(*texts: str | None) -> list[str]:
    """The http(s) addresses written in the given source texts, in order, without repeats."""
    found: dict[str, None] = {}
    for text in texts:
        for url in URL.findall(text or ""):
            found.setdefault(url, None)
    return list(found)[:MAX_SOURCE_LINKS]
