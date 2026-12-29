"""Where a cited passage sits in its original: a link that scrolls to it, and the PDF page.

The original of each official source is kept in ``data/corpus_sources/<source_id>/``: ``meta.json`` (its URL),
``source.html`` or ``source.pdf``, and ``extracted.txt`` (the page's text; a PDF's pages start with
"===== PDF page N ====="). The corpus passage (``input/kb_*.md``) copies that text word for word, so its first words
are looked up in ``extracted.txt``, case and punctuation ignored:

- a web page gets a text-fragment link (``#:~:text=start,end``): Edge, Chrome, Firefox and Safari scroll to the
  words and highlight them;
- a PDF gets its page number, and a direct PDF link gets ``#page=N`` (a Google Drive viewer cannot be pointed at a
  page). Pages are read from the "PDF page" markers or form feeds; a few older snapshots have neither (QĐ 5445):
  they get no page, and the PDF is not read again here because that takes seconds.

A fragment is only made from words found in the original, and from its own text (with its punctuation), so it either
lands on the passage or the page opens as before. A snapshot holding several files ("===== FILE …", a bundle of
pages) or kept for another URL gives no anchor. Nothing here calls the network or a model.

The regulations of the packaged app come without the originals (251 MB): ``original`` in their ``meta.json``, "pdf" or
"html", says which one there was (scripts/release/corpus.py).
"""
from __future__ import annotations

import bisect
import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from app.core.paths import CORPUS

SOURCES = CORPUS / "data" / "corpus_sources"
START_WORDS = 8   # words of a passage line looked up in the original
END_WORDS = 6     # words of the passage's last found line, the end of the highlight
MIN_WORDS = 4     # a shorter line ("Điều 5.") matches too much to point at anything
MAX_SPAN = 1_500  # words between start and end: further apart, the end belongs to some other place
LINES_TRIED = 8   # passage lines tried for the start
_WORD = re.compile(r"\w+")
_SID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")
_PAGE = re.compile(r"^===== PDF page (\d+) =====$", re.MULTILINE)
_MARKER = re.compile(r"^===== .* =====$", re.MULTILINE)
_LIST_MARK = re.compile(r"^\s*(?:\d+[.)]|[-*+]|[a-zđ]\))\s+")
_SKIP = ("#", ">", "|", "Thuộc ")


@dataclass(frozen=True, slots=True)
class Anchor:
    url: str | None   # the original's link that scrolls to the passage, or None when it cannot be pointed at
    page: int | None  # the PDF page the passage starts on


@dataclass(frozen=True, slots=True)
class _Snapshot:
    url: str
    pdf: bool
    text: str
    words: tuple[str, ...]
    starts: tuple[int, ...]
    ends: tuple[int, ...]
    joined: str               # " w1 w2 … " (normalised words), searched with str.find
    word_at: tuple[int, ...]  # where each word starts in ``joined``
    pages: tuple[tuple[int, int], ...]  # (character offset in ``text``, page number)


def _norm(word: str) -> str:
    return unicodedata.normalize("NFC", word).lower()


def _words(text: str) -> list[str]:
    return [_norm(word) for word in _WORD.findall(unicodedata.normalize("NFC", text))]


@lru_cache(maxsize=32)
def _read(folder: str, stamp: int) -> _Snapshot | None:
    path = Path(folder)
    try:
        meta = json.loads((path / "meta.json").read_text(encoding="utf-8-sig"))
        text = unicodedata.normalize("NFC", (path / "extracted.txt").read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    url = meta.get("url") if isinstance(meta, dict) else None
    original = meta.get("original") if isinstance(meta, dict) else None
    pdf = original == "pdf" or (path / "source.pdf").exists()
    if not isinstance(url, str) or not (pdf or original == "html" or (path / "source.html").exists()):
        return None
    if any(not _PAGE.fullmatch(marker) for marker in _MARKER.findall(text)):
        return None  # several files in one snapshot: the words may come from a page other than ``url``
    matches = list(_WORD.finditer(text))
    words = tuple(_norm(match.group()) for match in matches)
    word_at, offset = [], 1
    for word in words:
        word_at.append(offset)
        offset += len(word) + 1
    pages = tuple((match.start(), int(match[1])) for match in _PAGE.finditer(text))
    if pdf and not pages and "\f" in text:  # pdftotext's page break
        pages = ((0, 1), *((match.end(), number) for number, match in enumerate(re.finditer("\f", text), start=2)))
    return _Snapshot(url, pdf, text, words, tuple(m.start() for m in matches), tuple(m.end() for m in matches),
                     " " + " ".join(words) + " ", tuple(word_at), pages)


def snapshot(source_id: str, sources: Path = SOURCES) -> _Snapshot | None:
    if not _SID.match(source_id or ""):
        return None
    folder = sources / source_id
    try:
        stamp = max((folder / "meta.json").stat().st_mtime_ns, (folder / "extracted.txt").stat().st_mtime_ns)
    except OSError:
        return None
    return _read(str(folder), stamp)


def _find(snap: _Snapshot, words: list[str], after: int = 0) -> int:
    """Index of the first word of ``words`` in the snapshot at or after word ``after``, or -1."""
    if not words or after >= len(snap.word_at):
        return -1
    at = snap.joined.find(" " + " ".join(words) + " ", snap.word_at[after] - 1)
    if at < 0:
        return -1
    return bisect.bisect_left(snap.word_at, at + 1)


def _lines(passage_text: str) -> list[list[str]]:
    lines = []
    for line in unicodedata.normalize("NFC", passage_text).splitlines():
        line = line.strip()
        if not line or line.startswith(_SKIP):
            continue
        words = _words(_LIST_MARK.sub("", line))
        if len(words) >= MIN_WORDS:
            lines.append(words)
    return lines


def _term(snap: _Snapshot, first: int, count: int) -> str | None:
    """The original's own text of ``count`` words from ``first``, on one line (a fragment term stays in one block)."""
    start = snap.starts[first]
    end = snap.ends[first + count - 1]
    piece = snap.text[start:end]
    if "\n" in piece:
        cut = piece.index("\n")
        kept = sum(1 for word_end in snap.ends[first:first + count] if word_end <= start + cut)
        if kept < MIN_WORDS:
            return None
        piece = piece[:cut]
    return " ".join(piece.split())


def _encode(term: str) -> str:
    return quote(term, safe="").replace("-", "%2D")  # "," "&" "-" are fragment syntax


def _page(snap: _Snapshot, word: int) -> int | None:
    if not snap.pages:
        return None
    at = bisect.bisect_right([offset for offset, _ in snap.pages], snap.starts[word]) - 1
    return snap.pages[at][1] if at >= 0 else None


def locate(source_id: str | None, url: str | None, passage_text: str, sources: Path = SOURCES) -> Anchor | None:
    """Where ``passage_text`` (a corpus passage of ``source_id``) is in the original at ``url``; None when not found."""
    if not source_id or not url:
        return None
    snap = snapshot(source_id, sources)
    if snap is None or snap.url != url:
        return None
    lines = _lines(passage_text)
    first = found = -1
    for index, words in enumerate(lines[:LINES_TRIED]):
        found = _find(snap, words[:START_WORDS])
        if found >= 0:
            first = index
            break
    if found < 0:
        return None
    page = _page(snap, found)
    if snap.pdf:
        if not page:
            return None
        direct = "drive.google.com" not in url and "#" not in url
        return Anchor(f"{url}#page={page}" if direct else None, page)
    start = _term(snap, found, min(START_WORDS, len(lines[first])))
    if not start:
        return None
    end = None
    for words in reversed(lines[first + 1:]):
        tail = words[-END_WORDS:]
        at = _find(snap, tail, found + 1)
        if 0 <= at and at - found <= MAX_SPAN:
            end = _term(snap, at, len(tail))
            break
    fragment = ":~:text=" + _encode(start) + ("," + _encode(end) if end else "")
    return Anchor(url + ("" if "#" in url else "#") + fragment, page)
