"""Shared importer for curriculum PDFs ("khung chương trình đào tạo") fetched into data/corpus_sources/<sid>/files/.

Per file: the text outside tables, page by page (PDF line wraps joined with corpus_builder_v4.normalize_pdf_lines,
words unchanged), and every table found by pdfplumber as a Markdown table:
- header rows (until the first row that holds a course code) are merged column-wise; a table that repeats the
  previous header (next page) continues it;
- a row with a single filled cell is a group label ("Cơ sở và cốt lõi ngành 50"): it becomes a bold line that
  starts a new table part with the same header;
- groups "Giáo dục quốc phòng…" and "Giáo dục thể chất…" are left out (identical in every programme and covered by
  their own rules; they pushed the GDQP rules out of the corpus questions gdqp-1 and gdqp-3);
- a merged cell (None from pdfplumber) repeats the value above it; an empty cell is "—" (legend under the table);
- columns empty in every row of a table are dropped.
Every number in a section is asserted to be in its file's text layer.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import md_table, write_update

ROOT = Path(__file__).resolve().parents[2]
COURSE = re.compile(r"\b[A-Z]{2,4}[0-9]{3,4}[A-Z]?\b|\bPExxxx\b")
SKIP_GROUP = re.compile(r"(?i)Giáo dục (?:quốc phòng|thể chất)|Physical Education|Military Education")
LEGEND = "Chú giải: \"—\" là ô để trống trên bản PDF."

# Programme names as in the 2026 admissions catalogue (hd-danh-muc-ctdt-2026).
NAMES = {
    "CH1": "Kỹ thuật Hóa học", "CH2": "Hóa học", "CH-E11": "Kỹ thuật Hóa dược", "CH-E20": "Hóa học Mỹ phẩm",
    "BF1": "Kỹ thuật Sinh học", "BF2": "Kỹ thuật Thực phẩm", "BF-E12": "Kỹ thuật Thực phẩm (chương trình tiên tiến)",
    "BF-E19": "Kỹ thuật sinh học (chương trình tiên tiến)", "EV1": "Kỹ thuật Môi trường",
    "EV2": "Quản lý Tài nguyên và Môi trường",
    "ME1": "Kỹ thuật Cơ điện tử", "ME2": "Kỹ thuật Cơ khí", "ME-GU": "Cơ khí Chế tạo máy - hợp tác với trường ĐH Griffith (Úc)",
    "TE3": "Kỹ thuật Hàng không", "TE-EP": "Cơ khí Hàng không (chương trình Việt - Pháp PFIEV)", "HE1": "Kỹ thuật Nhiệt",
    "MS1": "Kỹ thuật Vật liệu", "MS2": "Kỹ thuật Vi điện tử và Công nghệ nano", "MS3": "Công nghệ vật liệu Polyme và Compozit",
    "MS5": "Kỹ thuật In", "MS-E3": "Khoa học và Kỹ thuật Vật liệu", "TX1": "Công nghệ Dệt May",
    "ED2": "Công nghệ Giáo dục", "ED3": "Quản lý Giáo dục", "ED5": "Tâm lý học công nghiệp và tổ chức",
    "TROY-IT": "Khoa học Máy tính - ĐH Troy (Hoa Kỳ)", "MI1": "Toán-Tin", "MI2": "Hệ thống Thông tin quản lý",
    "MI-E22": "Khoa học tính toán cho các hệ thống thông minh",
    "PH1": "Vật lý Kỹ thuật", "PH2": "Kỹ thuật Hạt nhân", "PH3": "Vật lý Y khoa",
    "IT1": "CNTT: Khoa học Máy tính", "IT-E7": "Công nghệ Thông tin Global ICT",
    "IT-E15": "An toàn không gian số - Cyber Security", "IT-EP": "Công nghệ Thông tin Việt - Pháp",
    "ME-NUT": "Cơ điện tử - hợp tác với ĐHCN Nagaoka (Nhật Bản)", "ME-E1": "Kỹ thuật Cơ điện tử (chương trình tiên tiến)",
}


SPLIT_CODE = re.compile(r"\b([A-Z]) ([A-Z]{0,3}[0-9]{3,4}[A-Z]?)\b")


def clean(cell) -> str:
    """Cell text; a course code the letter-spaced text layer split ("M I1132") is joined ("MI1132")."""
    if cell in (None, ""):
        return ""
    return SPLIT_CODE.sub(r"\1\2", unicodedata.normalize("NFC", " ".join(str(cell).split())))


HEADER_WORDS = re.compile(r"(?i)(?:TÍN CHỈ|KHỐI LƯỢNG|KHỐI|LƯỢNG|KỲ HỌC|HỌC KỲ|MÃ SỐ|MÃ HP|HP|\(Credits?\)|\(Semester\))")
NOT_TEXT = re.compile(r"[-–—\d.,()+ TCtc]*|[A-Z]\d+(?:\.\d+)*\.?")  # credits, dashes, item numbers ("A3.1.")


# A row holding only a wrapped piece of a bilingual name: "(Introduction to Artificial", "Intelligence)".
CONTINUATION = re.compile(r"\(.*|[^(]*\)")


def wrapped(text: str, row, state: dict) -> bool:
    """A single-text row that continues the row above instead of starting a group: a wrapped English name
    ("(Introduction to Artificial", "Intelligence)"), a wrapped Vietnamese name ("toán (Data Structures and
    Algorithms)" under "Cấu trúc dữ liệu và thuật"), i.e. lower-case start, or the "(English)" half of a course
    name whose Vietnamese half above has none yet."""
    if CONTINUATION.fullmatch(text) or text[:1].islower():
        return True
    # The English half carried over to the top of the next page's table ("Measurement Techniques" under "Kỹ thuật
    # đo …"): plain ASCII words, not a module title. A Vietnamese group label at the top of a page stays a label.
    # Only in a bilingual table (the row above has Vietnamese): an English-only programme's page-top label
    # ("Free Electives (Choose 7 …)", TROY-IT) is a real group; so is any label carrying credit figures.
    if state.get("table_start") and text.isascii() and not text.lower().startswith(("module", "modul")) \
            and not re.search(r"\d", text):
        above = state.get("label") if state.get("last_kind") == "group" else " ".join(state.get("last") or [])
        return not (above or "").isascii()
    column = next(i for i, c in enumerate(row) if clean(c))
    last = state.get("last") or []
    name = last[column] if state.get("last_kind") == "course" and column < len(last) else ""
    # A cell's later lines split into their own row: the text sits in the course-name column of the row above and
    # every cell to its left is absent (None, not an empty cell), as in "Tư tưởng Hồ Chí" / "Minh". A group
    # label starts in the first column.
    if column > 0 and all(c is None for c in row[:column]) and name and not NOT_TEXT.fullmatch(name) \
            and not COURSE.search(name):
        return True
    if state.get("last_kind") != "course" or "(" not in text:
        return False
    column = next(i for i, c in enumerate(row) if clean(c))
    last = state["last"]
    name = last[column] if column < len(last) else ""
    return bool(name) and "(" not in name and not NOT_TEXT.fullmatch(name) and not COURSE.search(name)


def single(row) -> str | None:
    """A group label row ("Cơ sở và cốt lõi ngành | 50", "A3.1. Giáo dục thể chất"): no course code and exactly
    one cell of words (the others only numbers, dashes or an item number). Returns the row's text, else None."""
    filled = list(dict.fromkeys(clean(c) for c in row if clean(c)))  # a colspan label repeats across cells
    if not filled or any(COURSE.search(c) for c in filled):
        return None
    words = [c for c in filled if not NOT_TEXT.fullmatch(c)]
    if len(words) == 1 and HEADER_WORDS.fullmatch(words[0]):
        return None  # a piece of a header row ("TÍN CHỈ"), not a group
    return " ".join(filled) if len(words) == 1 else None


def table_parts(rows: list[list], state: dict) -> list[tuple[str | None, list[str], list[list[str]]]]:
    """[(group label or None, header, data rows)] for one pdfplumber table; `state` carries the header, the current
    group label and the skip flag across the tables of one file."""
    # The first data row holds a course code, or a row number ("8 | Tự chọn trong danh mục | Tự chọn thể dục 1"):
    # header rows never start with a bare number.
    if all(sum(1 for c in row if clean(c)) <= 1 for row in rows):
        return []  # a cell's content cut off as its own table (a prerequisite list "ED3440, ED3530,")
    first = next((i for i, row in enumerate(rows)
                  if any(COURSE.search(clean(c)) for c in row) or re.fullmatch(r"\d{1,3}", clean(row[0]) if row else "")),
                 None)
    if first is None:
        if len(rows) <= 2 and max(len(r) for r in rows) <= 1:
            return []  # a header cell pdfplumber cut off as its own table ("MÃ SỐ / HP")
        return [(None, [clean(c) for c in rows[0]], [[clean(c) for c in r] for r in rows[1:]])]  # keep it whole
    head_rows, body = rows[:first], rows[first:]
    while head_rows and single(head_rows[-1]) is not None:  # a group label just above the first course row
        body.insert(0, head_rows.pop())
    if head_rows:
        # A title row spanning the whole table ("NGÀNH TOÁN TIN") is not a column name; a row-spanned header cell
        # repeats down the header rows, so each column keeps each distinct text once.
        head_rows = [r for r in head_rows if len({clean(c) for c in r}) > 1] or head_rows
        header = [" ".join(dict.fromkeys(clean(r[i]) for r in head_rows if i < len(r) and clean(r[i])))
                  for i in range(len(rows[0]))]
        state["header"] = header
    header = state.get("header") or [""] * len(rows[0])
    parts, current, above = [], [], [""] * len(header)
    label = state.get("label")
    for position, row in enumerate(body):
        state["table_start"] = position == 0
        group = single(row)
        if group is not None and state.get("last") is not None and wrapped(group, row, state):
            # The English name wrapped onto its own row ("Nhập môn Trí tuệ nhân tạo" / "(Introduction to Artificial"
            # / "Intelligence)"): it belongs to the row above, a course or a group label, not a new group.
            if state.get("last_kind") == "group":
                label = state["label"] = f"{label} {group}"
                continue
            last, column = state["last"], next(i for i, c in enumerate(row) if clean(c))
            if column >= len(last) or not last[column]:  # else the name cell of the course row above
                column = next((i for i, c in enumerate(last) if c and not COURSE.search(c) and not NOT_TEXT.fullmatch(c)), None)
            if column is not None:
                last[column] = f"{last[column]} {group}"
                continue
        if group is not None:
            state["last_kind"] = "group"
            state["last"] = []
            if current and not state.get("skip"):
                parts.append((label, header, current))
            label, current = group, []
            state["label"], state["skip"] = group, bool(SKIP_GROUP.search(group))
            continue
        if state.get("skip"):
            continue
        cells = [clean(c) for c in row] + [""] * (len(header) - len(row))
        codes = [m.group(0) for c in cells for m in [COURSE.search(c)] if m]
        if codes and codes[0].startswith(("MIL", "PE")):
            continue  # GDQP-AN / GDTC course whose group label the PDF split across rows
        # A merged (row-spanned) cell repeats down its column; a column without a header is a layout gap whose
        # stray text must not be copied onto every row below (BF-E19: "An toàn sinh học …" down to row 72).
        merged = [above[i] if i < len(row) and row[i] is None and header[i] else c
                  for i, c in enumerate(cells[:len(header)])]
        above = merged
        current.append(merged)
        state["last"], state["last_kind"] = merged, "course"
    if current and not state.get("skip"):
        parts.append((label, header, current))
    return parts


def semester_columns(header, rows):
    """{column: semester} when the table is a semester grid: a header cell or the first row numbers columns 1, 2, 3…
    in order (a value in that column = the course is taken in that semester)."""
    for candidate in ([header] + rows[:1]):
        found = {i: re.search(r"(?:^|\D)(\d(?: ?\d)?)$", c or "") for i, c in enumerate(candidate)}
        numbers, expected = {}, 1
        for i in sorted(found):  # the run of columns numbered 1, 2, 3… (a later "ĐK K6" column ends it)
            match = found[i]
            if match and int(match[1].replace(" ", "")) == expected:
                numbers[i], expected = expected, expected + 1
            elif numbers:
                break
        if len(numbers) >= 6:
            return numbers, candidate is not header
    return {}, False


def render(label, header, rows) -> str:
    grid, numbers_row = semester_columns(header, rows)
    if grid:
        rows = rows[1:] if numbers_row else rows
        first = min(grid)
        header = header[:first] + ["Kỳ học (theo lưới học kỳ)"]
        rows = [r[:first] + [", ".join(str(grid[i]) for i in sorted(grid) if i < len(r) and r[i])] for r in rows]
    keep = [i for i in range(len(header)) if header[i] or any(r[i] for r in rows if i < len(r))]
    head = [header[i] or "—" for i in keep]
    body = [[(r[i] if i < len(r) else "") for i in keep] for r in rows]
    text = (f"**{label}**\n\n" if label else "") + md_table(head, body)
    return text + ("\n\n" + LEGEND if any("" == c for r in body for c in r) or "—" in head else "")


def file_sections(path: Path, code: str, title: str, label: str, pages: list | None = None,
                  stop: str | None = None) -> list[str]:
    """`pages`: [[first, last], …] (1-based, inclusive) to read only the curriculum part of a long book (structure,
    course list, study plan, change log), not its course outlines; numbers are still checked against the whole file."""
    sections, state = [], {}
    wanted = {n for a, b in pages for n in range(a, b + 1)} if pages else None
    with pdfplumber.open(path) as pdf:
        page_text = "\n".join(p.extract_text() or "" for p in pdf.pages)
        prose, tables = [], []
        for number, page in enumerate(pdf.pages, 1):
            if wanted is not None and number not in wanted:
                continue
            found = page.find_tables()
            outside = page
            for table in found:
                outside = outside.outside_bbox(table.bbox)
            text = (outside.extract_text() or "").strip()
            if text:
                prose.append((number, text))
            for table in found:
                tables.extend(table_parts(table.extract(), state))
    name = f"{code} {NAMES.get(code, '')}".strip()
    if prose:
        body = normalize_pdf_lines("\n".join(t for _, t in prose))
        sections.append(f"## {name}: văn bản chương trình đào tạo ({title}), phần chữ — {label}\n\n{body}")
    for group, header, rows in tables:
        if stop and group and re.match(stop, group):
            break  # `stop`: the first group of a part not imported (the master's blocks of an integrated programme)
        heading = f"## {name}: học phần" + (f" — {group}" if group else "") + f" ({title}) — {label}"
        sections.append(heading + "\n\n" + render(group, header, rows))
    flat = " ".join(page_text.split())
    for section in sections:
        for line in section.splitlines():
            if line.startswith(("## ", "Chú giải:")):
                continue
            for number in re.findall(r"\d+(?:[.,]\d+)*", line):
                assert number in flat, (path.name, number, line[:90])
    return sections


def html_table_rows(table) -> list[list[str]]:
    """Rows of a BeautifulSoup <table> with rowspan/colspan cells repeated on every row/column they cover (corpus data
    rule), for curricula published as web pages; the rows then go through table_parts like a PDF table."""
    grid, pending = [], {}  # pending: column -> (text, rows left)
    for tr in table.find_all("tr"):
        row, col = [], 0
        cells = tr.find_all(["td", "th"])
        while cells or col in pending:
            if col in pending:
                text, left = pending[col]
                row.append(text)
                if left - 1 == 0:
                    del pending[col]
                else:
                    pending[col] = (text, left - 1)
                col += 1
                continue
            td = cells.pop(0)
            text = clean(td.get_text(" "))
            for _ in range(int(td.get("colspan", 1) or 1)):
                if int(td.get("rowspan", 1) or 1) > 1:
                    pending[col] = (text, int(td["rowspan"]) - 1)
                row.append(text)
                col += 1
        grid.append(row)
    width = max(len(r) for r in grid)
    return [r + [""] * (width - len(r)) for r in grid]


def html_sections(rows: list[list[str]], code: str, title: str, label: str, page_text: str) -> list[str]:
    """Sections for one curriculum table read with html_table_rows; every number is asserted to be in page_text."""
    name = f"{code} {NAMES.get(code, '')}".strip()
    sections = []
    for group, header, body in table_parts(rows, {}):
        heading = f"## {name}: học phần" + (f" — {group}" if group else "") + f" ({title}) — {label}"
        sections.append(heading + "\n\n" + render(group, header, body))
    flat = " ".join(page_text.split())
    for section in sections:
        for line in section.splitlines():
            if line.startswith(("## ", "Chú giải:")):
                continue
            for number in re.findall(r"\d+(?:[.,]\d+)*", line):
                assert number in flat, (code, number, line[:90])
    return sections


def main(sid: str, label: str, scope: str, validity: str = "hien_hanh", extra: list[str] | None = None) -> None:
    folder = ROOT / "data/corpus_sources" / sid
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    sections = list(extra or [])  # sections the caller built (e.g. a khoa → programme table)
    for name, info in meta["files"].items():
        path = folder / "files" / name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == info["sha256"], name
        parts = file_sections(path, info["programme"], info.get("title") or name.rsplit(".", 1)[0], label,
                              info.get("use_pages"), info.get("stop_group"))
        sections += parts
        print(f"  {info['programme']} {name}: {len(parts)} sections")
    front = {
        "source_id": sid, "title": label, "doc_type": "huong_dan", "decision_number": None, "issued_on": None,
        "effective_from": None, "supersedes": [], "validity": validity,
        "applies_to": {"level": ["dai_hoc"], "cohorts": None, "programs": None},
        "source_url": meta["url"], "linked_from": meta.get("linked_from"), "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf", "scope": scope,
    }
    write_update(sid, "07_chuong_trinh", front, sections)
    print(f"{sid}: {len(sections)} sections")
