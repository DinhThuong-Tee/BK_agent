"""The changed lines the page shows of an edited copy (app/core/changed_lines.py)."""
from __future__ import annotations

import random
import time

from app.core import changed_lines


def test_every_changed_line_with_three_around_it():
    old = "\n".join(f"dòng {n}" for n in range(1, 101))
    new = old.replace("dòng 20\n", "dòng hai mươi\n").replace("dòng 80\n", "")
    shown = [(line["kind"], line["text"], line["old"], line["new"]) for line in changed_lines.between(old, new)]
    assert shown == [("gap", "", None, None), *[("same", f"dòng {n}", n, n) for n in (17, 18, 19)], ("del", "dòng 20", 20, None),
                     ("add", "dòng hai mươi", None, 20), *[("same", f"dòng {n}", n, n) for n in (21, 22, 23)], ("gap", "", None, None),
                     *[("same", f"dòng {n}", n, n) for n in (77, 78, 79)], ("del", "dòng 80", 80, None),
                     *[("same", f"dòng {n}", n, n - 1) for n in (81, 82, 83)], ("gap", "", None, None)]
    assert changed_lines.between(old, old) == [] or all(line["kind"] in ("same", "gap") for line in changed_lines.between(old, old))
    assert [line["kind"] for line in changed_lines.between("", "a\nb")] == ["add", "add"]


def _check(old: str, new: str, lines: list[dict]) -> None:
    """The removed and added lines, put on the old text, make the new one."""
    a, b = changed_lines.split(old), changed_lines.split(new)
    for line in lines:
        assert line["old"] is None or a[line["old"] - 1].rstrip("\n") == line["text"]
        assert line["new"] is None or b[line["new"] - 1].rstrip("\n") == line["text"]
    gone = {line["old"] for line in lines if line["kind"] == "del"}
    come = {line["new"] for line in lines if line["kind"] == "add"}
    assert [text for n, text in enumerate(a, 1) if n not in gone] == [text for n, text in enumerate(b, 1) if n not in come], (old, new)


def test_the_shown_lines_make_the_new_text():
    for seed in range(300):
        chance = random.Random(seed)
        old = "".join(chance.choice("ab\n") for _ in range(40))
        cuts = sorted(chance.sample(range(41), 6))
        spans = [(start, end, "".join(chance.choice("xy\n") for _ in range(chance.randrange(4)))) for start, end in zip(cuts[::2], cuts[1::2])]
        new = changed_lines.spliced(old, spans, 0, len(old))
        _check(old, new, changed_lines.between(old, new))
        _check(old, new, changed_lines.changed_lines(old, new, spans))


def test_a_long_text_is_compared_quickly():
    lines = [f"{n % 7}" for n in range(150_000)]
    lines[10], lines[149_000] = "đầu", "cuối"
    old = "\n".join(lines)
    started = time.monotonic()
    shown = changed_lines.between(old, old.replace("đầu", "ĐẦU").replace("cuối", "CUỐI"))
    assert {"đầu", "ĐẦU", "cuối", "CUỐI"} <= {line["text"] for line in shown} and time.monotonic() - started < 5
