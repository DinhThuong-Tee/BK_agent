"""Import Quy định ngoại ngữ áp dụng từ K68 (2024): Điều 1–7 and Phụ lục 1–9.

Source: signed PDF (24 pages) on ctt.hust.edu.vn (bài viết 43411). The decision
number is blank; page-1 signatures are dated 08/03/2024; the regulation caption says
"ngày tháng 03 năm 2024". Điều 7: applies from năm học 2023-2024 to programmes from
khóa 68 on; K70 and K71 have their own regulations (qd10728-2025, hd-ngoaingu-k71-2026).

Tables come from the PDF text layer (pdfplumber) and were compared with page images
(see verify.md). Merged cells are repeated; cells that are empty in the original
become "—" (legend in each section).
"""

from pathlib import Path
import re
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import (article_sections, decision_sections, join_codes, load_meta, md_table,
                                       page_texts, repair_vietnamese, write_update)

SID = "hd-ngoaingu-k68-2024"
LABEL = "Quy định ngoại ngữ từ K68 (2024)"
EMPTY_NOTE = "Ô \"—\" là ô để trống trong bản gốc."


def clean(cell):
    return None if cell is None else re.sub(r"\s+", " ", cell).strip()


def resolve_merged(table):
    """Extracted rows where every None (cell covered by a merged cell) takes the text of the
    merged cell whose box covers it — vertical and horizontal merges alike."""
    raw = table.extract()
    boxes = [row.cells for row in table.rows]
    ncol = len(raw[0])
    xs = []
    for c in range(ncol):
        spans = [b[c] for b in boxes if b[c] is not None]
        xs.append(min((s[2] - s[0], s) for s in spans)[1] if spans else None)
    texts = {}
    for r, row in enumerate(boxes):
        for c, box in enumerate(row):
            if box is not None:
                texts[box] = clean(raw[r][c])
    out = []
    for r, row in enumerate(boxes):
        ys = [b for b in row if b is not None]
        y_mid = (min(b[1] for b in ys) + min(b[3] for b in ys)) / 2 if ys else None
        cells = []
        for c, box in enumerate(row):
            if box is not None:
                cells.append(clean(raw[r][c]))
                continue
            x_mid = (xs[c][0] + xs[c][2]) / 2 if xs[c] else None
            cover = [b for b in texts if x_mid is not None and y_mid is not None
                     and b[0] - 0.5 <= x_mid <= b[2] + 0.5 and b[1] - 0.5 <= y_mid <= b[3] + 0.5]
            cells.append(texts[cover[0]] if cover else None)
        out.append(cells)
    return out, raw


def convert(table):
    """pdfplumber table -> (headers, body rows) with merged cells resolved."""
    rows, raw = resolve_merged(table)
    raw = [[clean(c) for c in r] for r in raw]
    two_row_header = len(raw) > 2 and any(raw[0][c] is None and raw[1][c] not in (None, "")
                                          for c in range(len(raw[0])))
    if two_row_header:
        headers = []
        for c in range(len(raw[0])):
            top = rows[0][c] or ""
            bottom = raw[1][c] if raw[1][c] not in (None, "") else ""
            headers.append(f"{top} {bottom}".strip() if bottom and bottom != top else top)
        body = rows[2:]
    else:
        headers, body = rows[0], rows[1:]
    body = [[c if c is not None else "" for c in r] for r in body]
    headers = [h if h else "—" for h in headers]
    return headers, body


def page_items(page, number):
    """Ordered list of ('text', str) and ('table', rows) for one page."""
    tables = page.find_tables()
    items = []
    def outside(obj):
        return not any(t.bbox[0] - 1 <= obj["x0"] and obj["x1"] <= t.bbox[2] + 1 and
                       t.bbox[1] - 1 <= obj["top"] and obj["bottom"] <= t.bbox[3] + 1 for t in tables)
    text_page = page.filter(lambda o: o.get("object_type") != "char" or outside(o))
    words = text_page.extract_words(keep_blank_chars=True, use_text_flow=True)
    lines = {}
    for w in words:
        lines.setdefault(round(w["top"] / 3), []).append(w)
    text_lines = sorted((min(w["top"] for w in ws), " ".join(w["text"] for w in sorted(ws, key=lambda w: w["x0"])))
                        for ws in lines.values())
    for t in tables:
        items.append((t.bbox[1], "table", t))
    for top, line in text_lines:
        line = " ".join(line.split())
        if not line or re.fullmatch(r"\d{1,2}", line):
            continue  # blank line or page number
        items.append((top, "text", line))
    items.sort(key=lambda x: x[0])
    return [(kind, value) for _, kind, value in items]


def appendix_sections(pdf):
    stream = []
    for index in range(4, 24):
        number = index + 1
        for kind, value in page_items(pdf.pages[index], number):
            if kind == "table":
                headers, body = convert(value)
                first = clean(value.extract()[0][0]) or ""
                if stream and stream[-1][0] == "table" and not re.match(r"(TT|Số tín chỉ tích lũy|Bậc cơ sở|Chứng chỉ|Goethe|JLPT|LOẠI)", first) \
                        and len(headers) == len(stream[-1][1]):
                    stream[-1][2].extend([headers] + body)  # continuation of the previous page's table
                    stream[-1][3].append(number)
                else:
                    stream.append(["table", headers, body, [number]])
            else:
                if stream and stream[-1][0] == "text":
                    stream[-1][1] += "\n" + value
                else:
                    stream.append(["text", value])
    # Split into appendix -> blocks.
    sections, current, title = [], [], None
    def flush():
        if title:
            sections.append((title, current[:]))
    for item in stream:
        if item[0] == "text":
            text, changes = repair_vietnamese(item[1])
            assert not changes, changes
            for chunk in re.split(r"(?m)^(?=PHỤ LỤC \d)", text):
                m = re.match(r"PHỤ LỤC (\d)\n([^\n]+(?:\n(?!Bảng|\d\.)[^\n]+)?)", chunk)
                if m:
                    flush()
                    title, current = (m[1], " ".join(m[2].split())), []
                    chunk = chunk[m.end():]
                if chunk.strip():
                    current.append(("text", chunk.strip()))
        else:
            current.append(("table", item[1], item[2], item[3]))
    flush()
    assert [t[0] for t, _ in sections] == [str(i) for i in range(1, 10)], [t[0] for t, _ in sections]
    return sections


CAPTION = re.compile(r"(Bảng \d\.\d|\d\. Bảng)")
# The programs each appendix covers (its own title, Phụ lục 1). Without this every table carried the document's
# "chính quy" scope, so the Elitech table (Phụ lục 5) read as the rule for standard programmes (T-QA-10b).
APPENDIX_PROGRAMS = {
    "3": "CTĐT chuẩn",
    "4": "CTĐT tài năng",
    "5": "Elitech, tăng cường ngoại ngữ (tiếng Anh)",
    "6": "hợp tác quốc tế (tiếng Anh)",
    "7": "PFIEV, CNTT Việt–Pháp",
    "8": "CTĐT tiếng Đức",
    "9": "CTĐT tiếng Nhật",
}

APPENDIX_SHORT = {"3": "chương trình chuẩn", "4": "tài năng", "5": "Elitech", "6": "hợp tác quốc tế", "7": "PFIEV",
                  "8": "tiếng Đức", "9": "tiếng Nhật"}


def render(appendix, blocks):
    """One section per table. Text before a table's caption goes with it; notes after the
    table (legends such as "[1]: …") stay with that table until the next "Bảng …" caption."""
    number, title = appendix
    units, current = [], {"pre": [], "table": None, "post": [], "caption": None}

    def close():
        if current["table"] or current["pre"] or current["post"]:
            units.append(dict(current))

    for block in blocks:
        if block[0] == "text":
            for line in block[1].splitlines():
                if CAPTION.match(line) and current["table"] is not None:
                    close()
                    current = {"pre": [], "table": None, "post": [], "caption": None}
                if CAPTION.match(line) and current["caption"] is None:
                    current["caption"] = line
                (current["post"] if current["table"] is not None else current["pre"]).append(line)
        else:
            if current["table"] is not None:  # two tables without caption in between
                close()
                current = {"pre": [], "table": None, "post": [], "caption": None}
            current["table"] = block
    close()
    out = []
    for i, unit in enumerate(units, 1):
        parts = []
        if unit["pre"]:
            parts.append(normalize_pdf_lines("\n".join(unit["pre"])))
        if unit["table"]:
            _, headers, body, pages = unit["table"]
            body = [r for r in body if r != headers]
            parts.append(md_table(headers, body))
            if any(c == "" for r in body for c in r):
                parts.append(EMPTY_NOTE)
            if any("295÷215" in c or "220÷340" in c for r in body for c in r):
                parts.append("Ghi chú biên tập: cột TOEIC 4 kỹ năng – Đọc ghi \"295÷215\" (Bậc 3.3) và \"220÷340\" (Bậc 3.4) "
                             "đúng như bản gốc, không sửa; hai khoảng này không tăng dần như các dòng khác, có thể là lỗi gõ "
                             "trong bản gốc. Cần đối chiếu với Ban Đào tạo khi dùng.")
        if unit["post"]:
            parts.append(normalize_pdf_lines("\n".join(unit["post"])))
        if unit["table"]:
            parts.append(f"Nguồn bảng: trang PDF {', '.join(map(str, unit['table'][3]))}.")
        m = re.match(r"(?:(\d)\. )?(Bảng(?: \d\.\d)?)\.? ?(.*)", unit["caption"] or "")
        if m:
            label = m[2] if m[2] != "Bảng" else f"Bảng {m[1]}"
            name = m[3].strip() or title
        else:
            label, name = "", title
        parts.insert(0, f"Thuộc Phụ lục {number}: {title}.")
        if str(number) in APPENDIX_PROGRAMS:
            parts.insert(0, f"<!-- applies_to: programs={APPENDIX_PROGRAMS[str(number)]} -->")
        program = APPENDIX_SHORT.get(str(number))
        # The programme in the heading too: the tables of Phụ lục 3, 5 and 6 share one caption, so the search ranked
        # the Elitech table above the standard one for "chương trình chuẩn" (T-QA-10b).
        name = f"{name} ({program})" if program and program.lower() not in name.lower() else name
        out.append(f"## Phụ lục {number}{(' ' + label) if label else ''} — {LABEL}: {name}\n\n" + "\n\n".join(parts))
    return out


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 24
        texts = page_texts(pdf)
        appendices = appendix_sections(pdf)
    text, changes = repair_vietnamese("\n".join(texts[:4]))
    assert not changes, changes
    head, regulation = text.split("Giám đốc Đại học Bách khoa Hà Nội)", 1)
    head = head.rsplit("QUY ĐỊNH\n", 1)[0]
    sections = decision_sections(head, LABEL, {1: "Ban hành Quy định", 2: "Giao nhiệm vụ thực hiện",
                                               3: "Trách nhiệm thi hành"},
                                 "Bản PDF công bố để trống số và ngày quyết định; các chữ ký số trên trang 1 ghi ngày 08/03/2024.")
    sections += [s for _, s in article_sections(regulation, LABEL, 7)]
    for appendix, blocks in appendices:
        sections += render(appendix, blocks)
    body = "\n".join(sections)
    for needle in ("Đến 63TC", "IELTS 5.5 hoặc chứng chỉ tiếng Anh tương đương 4 kỹ năng", "DELF B1 và TOEIC 600",
                   "khóa 68 trở về sau", "Kết quả thi này có giá trị công nhận trong vòng 2 năm"):
        assert needle in body, needle
    front = {
        "source_id": SID,
        "title": "Quy định phân loại trình độ đầu vào, chương trình môn học và chuẩn ngoại ngữ từ K68",
        "doc_type": "quy_dinh",
        "decision_number": None,
        "issued_on": "2024-03-08",
        "effective_from": "năm học 2023-2024, khóa 68 trở về sau (Điều 7)",
        "supersedes": [],
        "validity": "hien_hanh",
        "applies_to": {"level": ["dai_hoc"], "cohorts": "K68–K69 (K70, K71 có quy định riêng)",
                       "programs": "chính quy, trừ ngành Ngôn ngữ Anh (Điều 1)"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "bang_tu_anh",
        "scope": "Quyết định Điều 1–3, Quy định Điều 1–7, Phụ lục 1–9 (24 trang).",
    }
    write_update(SID, "09_ngoai_ngu", front, [join_codes(s) for s in sections])
    print(f"{SID}: 7 articles, {len(appendices)} appendices, {len(sections)} sections")


if __name__ == "__main__":
    main()
