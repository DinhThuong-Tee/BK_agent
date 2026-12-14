"""Read a Trường Kinh tế (SEM) one-page study plan ("Kế hoạch học tập chuẩn"): a grid of Year/Semester rows whose
cells hold course lines, then the concentration and internship course tables.

A grid cell often holds two text columns with no ruling between them, so pdfplumber's cell text interleaves
their lines ("EM4617 - Kinh tế vận hành HTĐ/Power System / Operating Economics EM4736 - Kế toán …"). Each cell is
therefore re-read from its words: the x positions where course-code lines start split it into columns, and each
column's lines are read top to bottom; a line that does not start a new item (a course code, a block title) is
the wrapped tail of the item above. Values are verbatim; numbers are checked against the page text.
"""

from __future__ import annotations

import re

import pdfplumber

CODE = re.compile(r"^\(?[A-Z]{2,4}\d{4}[A-Z]?\b|^MIxxxx")
STARTS = ("GIÁO DỤC", "GDĐC", "General", "Tự chọn", "Học phần", "HP bổ trợ", "Complementary", "Electives",
          "Internship", "Concentration")


def _segments(words, gap=12):
    """Physical lines cut at wide horizontal gaps: [(top, x0, text)]. Two text boxes side by side on one line
    ("EM4218 - HTTT quản lý/…   Tự chọn định hướng/Concentration -") become two segments."""
    rows = []
    for word in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if rows and abs(rows[-1][0] - word["top"]) < 3:
            rows[-1][1].append(word)
        else:
            rows.append([word["top"], [word]])
    segments = []
    for top, ws in rows:
        ws.sort(key=lambda w: w["x0"])
        current = [ws[0]]
        for word in ws[1:]:
            if word["x0"] - current[-1]["x1"] > gap:
                segments.append((top, current[0]["x0"], " ".join(w["text"] for w in current)))
                current = []
            current.append(word)
        segments.append((top, current[0]["x0"], " ".join(w["text"] for w in current)))
    return segments


def _items(lines):
    items = []
    for line in lines:
        if not items or CODE.match(line) or line.startswith(STARTS):
            items.append(line)
        else:
            items[-1] = f"{items[-1]} {line}"
    return items


def cell_columns(page, bbox) -> list[list[str]]:
    """The text columns of one grid cell, each as a list of items: segments grouped by their left edge (a gap of
    more than 40 pt between sorted left edges starts a new column), read top to bottom."""
    words = page.crop(bbox).extract_words(keep_blank_chars=False, use_text_flow=False)
    if not words:
        return []
    segments = _segments(words)
    lefts = sorted({round(x) for _, x, _ in segments})
    starts = [lefts[0]] + [x for prev, x in zip(lefts, lefts[1:]) if x - prev > 40]
    columns = []
    for i, left in enumerate(starts):
        right = starts[i + 1] if i + 1 < len(starts) else bbox[2] + 1
        part = sorted((s for s in segments if left <= round(s[1]) < right), key=lambda s: (s[0], s[1]))
        if part:
            columns.append(_items([text for _, _, text in part]))
    return columns


def _clean(value) -> str:
    return " ".join((value or "").split())


def read(path):
    """(plan rows [(semester, [column items])], tables [(label, header, row)], notes [text], page text).

    Grid rows are re-read word by word (cell_columns). The course tables below use pdfplumber's own cell text
    (cropping a cell box also catches the neighbouring row's characters) and keep cell positions: a header row
    with several "Course ID" columns holds tables side by side, each starting at one of those columns, and a block
    title row names the table(s) whose columns it covers."""
    with pdfplumber.open(path) as pdf:
        page = pdf.pages[0]
        text = page.extract_text() or ""
        plan, tables, notes = [], [], []
        header, starts, labels = None, [0], {}
        for table in page.find_tables():
            for row, raw in zip(table.rows, table.extract()):
                values = [_clean(v) for v in raw]
                filled = [(i, v) for i, v in enumerate(values) if v]
                if not filled:
                    continue
                if re.match(r"Year \d+ Semester \d+", filled[0][1]):
                    cells = [c for c in row.cells]
                    plan.append((filled[0][1], [col for i, _ in filled[1:] for col in cell_columns(page, cells[i])]))
                    continue
                if any("Course ID" in v for _, v in filled):
                    header = values
                    starts = [i for i, v in enumerate(values) if "Course ID" in v]
                    continue
                if not any(CODE.match(v) for _, v in filled):
                    labels = {i: v for i, v in filled}  # block titles by the column they start in
                    continue
                if len(filled) == 1 and len(filled[0][1]) > 60:
                    notes.append(filled[0][1])  # a sentence listing courses, not a table row
                    continue
                for k, start in enumerate(starts):
                    end = starts[k + 1] if k + 1 < len(starts) else len(values)
                    part = values[start:end]
                    if not part or not CODE.match(part[0]):
                        continue
                    head = [h for h in (header or [])[start:end]]
                    keep = [j for j, h in enumerate(head) if h] or list(range(len(part)))
                    above = [v for i, v in sorted(labels.items()) if i <= start]
                    label = above[-1] if above else ""
                    tables.append((label, [head[j] for j in keep], [part[j] if j < len(part) else "" for j in keep]))
        return plan, tables, notes, text
