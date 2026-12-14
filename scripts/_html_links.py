"""Keep link targets when page HTML becomes plain text.

"Tham khảo mẫu đơn tại đây" is useless without the address behind "tại đây": the chatbot cannot
give students the form. Each web link becomes "text (https://…)":

- a link whose text already contains the address keeps its text unchanged;
- neighbouring links to the same address ("tại đây" + "(click)", or "(" + "Biểu mẫu" + ")" as three
  anchors) show the address once, after the last of them;
- a link with no text (an icon) shows the address only when no other link on the page names it;
- whitespace at either end of the link text is kept, so "tại đây</a>và" stays two words.

Anchors, mailto: and javascript: links keep only their text.
"""
from __future__ import annotations

import re
from urllib.parse import quote, urljoin

from bs4 import NavigableString


def _address(anchor, base_url):
    href = anchor["href"].strip()
    href = urljoin(base_url, href) if base_url else href
    if not href.lower().startswith(("http://", "https://")):
        return None
    # "Upload/Nguyen Quoc Dat/files/…" has raw spaces: a reader or a chat link would cut it at the
    # first space. Same encoding as the form tables (scripts/importers/_ctt_page.url); %XX kept.
    return quote(href, safe=":/?#[]@!$&'()*+,;=%-._~")


def _between_is_blank(anchor, following) -> bool:
    """Only spaces or punctuation lie between two anchors."""
    text = []
    for element in anchor.next_elements:
        if element is following:
            return not re.search(r"\w", "".join(text))
        if isinstance(element, NavigableString) and not any(parent is anchor for parent in element.parents):
            text.append(str(element))
            if re.search(r"\w", element):
                return False
    return False


def inline_links(soup, base_url: str | None = None) -> None:
    anchors = [a for a in soup.find_all("a", href=True) if _address(a, base_url)]
    named = {_address(a, base_url) for a in anchors if re.search(r"\w", a.get_text())}
    plans, previous_joined = [], False
    for index, anchor in enumerate(anchors):
        href = _address(anchor, base_url)
        raw = anchor.get_text(" ")
        text = " ".join(raw.split())
        following = anchors[index + 1] if index + 1 < len(anchors) else None
        joined_to_next = (following is not None and _address(following, base_url) == href
                          and _between_is_blank(anchor, following))
        bare = re.sub(r"^https?://", "", href).rstrip("/")
        if joined_to_next or href in text or bare in text:   # "www.ctsv.hust.edu.vn" already is the address
            shown = text                                  # the address follows later, or is the text itself
        elif previous_joined:
            shown = f"{text} ({href})".strip()            # last of a group: "(Biểu mẫu xem tại đây) (https://…)"
        elif not re.search(r"\w", text):
            shown = text if href in named else f"{text} ({href})".strip()   # an icon or a lone bracket
        else:
            shown = f"{text} ({href})"
        previous_joined = joined_to_next
        if shown:
            shown = (" " if raw[:1].isspace() else "") + shown + (" " if raw[-1:].isspace() else "")
        plans.append((anchor, shown))
    for anchor, shown in plans:
        anchor.replace_with(NavigableString(shown))
