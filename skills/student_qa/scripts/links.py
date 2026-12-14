"""Put the exact source address back into an answer.

Sources keep links percent-encoded ("…/Nguyen%20Quoc%20Dat/files/…"), but the answer model tends to
decode them ("…/Nguyen Quoc Dat/files/…"), which breaks the link at the first space. Any decoded copy
of an address that appears in the retrieved context is replaced by that exact address.
"""
from __future__ import annotations

import re
from urllib.parse import unquote

from app.core.links import URL as _URL


# A downloadable file rather than a page: office documents, PDFs, archives, and shared drive files.
_FILE = re.compile(r"\.(?:docx?|xlsx?|pptx?|pdf|zip|rar)(?:$|[?#])|//[^/]*sharepoint\.com/|//drive\.google\.com/", re.I)
# Every passage header; "Trang:" is absent for archive notes, whose files then keep their link.
_HEADER = re.compile(r"^\[Nguồn: [^\n]*?(?:\| Trang: (?P<page>https?://[^\]\s]+))?\]$", re.M)


def page_links(answer: str, context: str) -> str:
    """Point a form link at the page that lists the form, not at the file itself.

    Students asked for the page ("trang chứa link tải") so they see the form's name, its section and
    any notes next to it. Each file link of the answer that appears in a context passage is replaced
    by that passage's "Trang:" address; a page that is itself the file (a regulation PDF) is kept.
    """
    pages = {}
    headers = list(_HEADER.finditer(context))
    for index, match in enumerate(headers):
        if not match["page"]:
            continue
        end = headers[index + 1].start() if index + 1 < len(headers) else len(context)
        for url in _URL.findall(context[match.end():end]):
            if _FILE.search(url) and url != match["page"]:
                pages.setdefault(url, match["page"])
    for url in sorted(pages, key=len, reverse=True):
        answer = answer.replace(url, pages[url])
    return answer


_NOTE_IDS = r"S\d{3}(?:\s*[,/]\s*S\d{3})*"
_CODE_PHRASE = re.compile(
    r"(?P<named>(?:(?:các |những )?(?:nguồn|ghi chú|tài liệu)\s+)?THAM[_ ]KHAO(?:[_ ]NGOAI)?(?:\s*\((?:nguồn\s+)?" + _NOTE_IDS + r"\))?"
    r"|(?:nguồn|ghi chú)\s+" + _NOTE_IDS + r")"
    r"|(?P<bracket>\s*\((?:nguồn\s+)?" + _NOTE_IDS + r"\))"
    # Official files carry a source id with hyphens ("kb_01_quy_che__qd10370-2026_01.md", skills review #30).
    r"|(?P<file>\bkb_[\w-]+?\.md\b)", re.I)


def public_wording(answer: str) -> str:
    """Replace corpus codes the model may still copy ("nguồn THAM_KHAO (S011)", "(S052)", file names)."""
    def swap(match):
        if match["bracket"]:
            return ""
        if match["file"]:
            return "tài liệu tổng hợp tham khảo" if "__thamkhao_" in match["file"] else "tài liệu nguồn"
        return "tài liệu tổng hợp tham khảo"
    return _CODE_PHRASE.sub(swap, answer)


# A corpus code ("nguồn THAM_KHAO (S011, S012)", "kb_….md") is shorter than this; while the answer is still being
# written, its last STREAM_HOLD characters are held back so a code cut in half is never shown before it is replaced.
STREAM_HOLD = 64


def streamable(partial: str) -> str:
    """The part of a still-growing answer that may be shown: corpus codes replaced, the unfinished tail held back
    (cut at a space, so no word is split). The finished answer replaces it, links restored."""
    cleaned = public_wording(partial)
    cut = len(cleaned) - STREAM_HOLD
    if cut <= 0:
        return ""
    space = max(cleaned.rfind(" ", 0, cut), cleaned.rfind("\n", 0, cut))
    return cleaned[:space + 1] if space >= 0 else ""


def restore_links(answer: str, context: str) -> str:
    replacements = {}
    for url in dict.fromkeys(_URL.findall(context)):
        decoded = unquote(url)
        if decoded != url:
            replacements[decoded] = url
    # Longest first, so "…/files/a b.docx" is replaced before a shorter prefix of it.
    for decoded in sorted(replacements, key=len, reverse=True):
        exact = replacements[decoded]
        pattern = r"(?:https?://)?" + re.escape(decoded.removeprefix("https://").removeprefix("http://"))
        answer = re.sub(pattern, lambda _match: exact, answer)
    return answer
