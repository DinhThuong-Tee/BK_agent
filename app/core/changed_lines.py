"""Which lines a change of a text file removes and adds, for the page that shows an edited copy (file_copies.py) (docs/computer_files.md).

``spans`` is what is replaced in the old text: [(start, end, the new text)], in order and not overlapping."""
from __future__ import annotations

import difflib
from bisect import bisect_right

CONTEXT_LINES = 3
CONTEXT_CHARS = 300
LONG = 2_000


def spliced(text: str, spans: list[tuple[int, int, str]], start: int, end: int) -> str:
    """``text[start:end]`` with the spans replaced; none of them crosses the ends."""
    parts, at = [], start
    for first, last, replacement in spans:
        parts += [text[at:first], replacement]
        at = last
    return "".join([*parts, text[at:end]])


def split(text: str) -> list[str]:
    """The lines with their "\\n", counted as ``read_file`` counts them."""
    *lines, rest = text.split("\n")
    return [*(line + "\n" for line in lines), *([rest] if rest else [])]


def codes(text: str, new: str, spans: list[tuple[int, int, str]]) -> list[tuple[str, int, int, int, int]]:
    """What became of the lines, as difflib's opcodes. Only the lines an edit touched are compared: on a whole file of
    repeated lines difflib takes minutes."""
    old = split(text)
    offsets = [0]
    for line in old:
        offsets.append(offsets[-1] + len(line))
    found, at_old, at_new, taken = [], 0, 0, 0
    while taken < len(spans):
        first = max(0, bisect_right(offsets, spans[taken][0], hi=len(old)) - 1)
        last, start = first, taken
        while True:  # whole lines, with every edit that touches them; joined to the next line when the "\n" went
            while taken < len(spans) and (taken == start or spans[taken][0] < offsets[last]):
                last = max(last, bisect_right(offsets, spans[taken][1] - 1, hi=len(old)))
                taken += 1
            made = spliced(text, spans[start:taken], offsets[first], offsets[last])
            if not made or made.endswith("\n") or last == len(old):
                break
            last += 1
        found.append(("equal", at_old, first, at_new, at_new + first - at_old))
        at_old, at_new = first, at_new + first - at_old
        made_lines = split(made)
        found += [(kind, a1 + at_old, a2 + at_old, b1 + at_new, b2 + at_new) for kind, a1, a2, b1, b2
                  in difflib.SequenceMatcher(None, old[first:last], made_lines, autojunk=False).get_opcodes()]
        at_old, at_new = last, at_new + len(made_lines)
    found.append(("equal", at_old, len(old), at_new, at_new + len(old) - at_old))
    merged: list[tuple[str, int, int, int, int]] = []
    for code in found:
        if merged and code[0] == merged[-1][0] == "equal":
            merged[-1] = ("equal", merged[-1][1], code[2], merged[-1][3], code[4])
        else:
            merged.append(code)
    return merged


def changed_lines(old: str, new: str, spans: list[tuple[int, int, str]]) -> list[dict]:
    """Every removed and added line, whole, with CONTEXT_LINES around them: {kind: same|del|add|gap, text, old, new}."""
    return _shown(split(old), split(new), codes(old, new, spans))


def between(old: str, new: str) -> list[dict]:
    """``changed_lines`` of two texts, when what was replaced is not known. Only the middle that differs is compared; in a
    long one difflib leaves out the lines that come again and again, as it would take minutes."""
    a, b = split(old), split(new)
    first = 0
    while first < min(len(a), len(b)) and a[first] == b[first]:
        first += 1
    last = 0
    while last < min(len(a), len(b)) - first and a[-1 - last] == b[-1 - last]:
        last += 1
    middle = difflib.SequenceMatcher(None, a[first:len(a) - last], b[first:len(b) - last], autojunk=len(a) + len(b) - 2 * (first + last) > LONG)
    found = [("equal", 0, first, 0, first), *((kind, a1 + first, a2 + first, b1 + first, b2 + first) for kind, a1, a2, b1, b2 in middle.get_opcodes()),
             ("equal", len(a) - last, len(a), len(b) - last, len(b))]
    return _shown(a, b, found)


def _shown(a: list[str], b: list[str], found: list[tuple[str, int, int, int, int]]) -> list[dict]:
    lines: list[dict] = []

    def add(kind: str, text: str, at_old: int | None, at_new: int | None) -> None:
        text = text.rstrip("\r\n")
        if kind == "same":
            text = text[:CONTEXT_CHARS] + ("…" if len(text) > CONTEXT_CHARS else "")
        lines.append({"kind": kind, "text": text, "old": at_old, "new": at_new})

    for at, (kind, a1, a2, b1, b2) in enumerate(found):
        if kind == "equal":
            keep = [row for row in range(a2 - a1) if (at > 0 and row < CONTEXT_LINES) or (at < len(found) - 1 and row >= a2 - a1 - CONTEXT_LINES)]
            last = -1
            for row in keep:
                if row > last + 1:
                    lines.append({"kind": "gap", "text": "", "old": None, "new": None})
                add("same", a[a1 + row], a1 + row + 1, b1 + row + 1)
                last = row
            if last + 1 < a2 - a1 and at > 0:
                lines.append({"kind": "gap", "text": "", "old": None, "new": None})
            continue
        for row in range(a1, a2):
            add("del", a[row], row + 1, None)
        for row in range(b1, b2):
            add("add", b[row], None, row + 1)
    return lines
