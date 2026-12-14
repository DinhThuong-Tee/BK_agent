"""PDF page stream with tables resolved into Markdown (text layer PDFs with ruled tables).

Reuses page_items() and resolve_merged() of import_hd-ngoaingu-k68-2024.py: merged cells take the
text of the cell that covers them (bounding boxes). Grid columns that carry the same value in
every data row are one logical column; its header is the header text found anywhere in its span
(multi-row headers are joined top to bottom). A table continued on the next page (same header) is
appended to the previous one.
"""

from importlib import util
from pathlib import Path
import re

_spec = util.spec_from_file_location("k68", Path(__file__).with_name("import_hd-ngoaingu-k68-2024.py"))
_k68 = util.module_from_spec(_spec)
_spec.loader.exec_module(_k68)


def _clean(cell):
    return re.sub(r"\s+", " ", cell or "").strip()


def grid(table):
    """(headers, rows) of a pdfplumber table with merged cells resolved."""
    rows, _ = _k68.resolve_merged(table)
    rows = [[_clean(c) for c in r] for r in rows]
    head_n = 1
    while head_n < len(rows) and (rows[head_n][0] == "" or rows[head_n][0] == rows[0][0]):
        head_n += 1
    head, data = rows[:head_n], rows[head_n:]
    width = len(rows[0])
    starts = [0] + [j for j in range(1, width) if any(r[j] != r[j - 1] for r in data)]
    spans = [(s, (starts[k + 1] if k + 1 < len(starts) else width)) for k, s in enumerate(starts)]
    headers = []
    for a, b in spans:
        words = []
        for r in head:
            for j in range(a, b):
                if r[j] and r[j] not in words:
                    words.append(r[j])
        headers.append(" ".join(words))
    body = [[r[a] for a, _ in spans] for r in data]
    keep = [k for k in range(len(spans)) if headers[k] or any(r[k] for r in body)]
    return [headers[k] for k in keep], [[r[k] for k in keep] for r in body]


def stream(pdf, first_page=0):
    """Ordered ('text', line) / ('table', headers, rows, pages) items over the document."""
    out = []
    for index in range(first_page, len(pdf.pages)):
        for kind, value in _k68.page_items(pdf.pages[index], index + 1):
            if kind == "table":
                headers, rows = grid(value)
                if out and out[-1][0] == "table" and out[-1][1] == headers:
                    out[-1][2].extend(rows)
                    out[-1][3].append(index + 1)
                else:
                    out.append(["table", headers, rows, [index + 1]])
            else:
                out.append(["text", value])
    return out


def text_with_placeholders(pdf, first_page=0):
    """(text, tables): the document text with each table replaced by its own paragraph "@@TABLE<n>@@";
    tables[n] = (headers, rows, pages). Restore with fill()."""
    parts, tables = [], []
    for item in stream(pdf, first_page):
        if item[0] == "table":
            parts.append(f"\n@@TABLE{len(tables)}@@\n")
            tables.append((item[1], item[2], item[3]))
        else:
            parts.append(item[1])
    return "\n".join(parts), tables


def fill(text, tables):
    """Replace "@@TABLE<n>@@" by the Markdown table, with blank lines around it and its source pages."""
    def table(m):
        headers, rows, pages = tables[int(m[1])]
        return f"\n\n{md(headers, rows)}\n\nNguồn bảng: trang PDF {', '.join(map(str, pages))}.\n\n"
    return re.sub(r"\n*@@TABLE(\d+)@@\n*", table, text).strip()


def md(headers, rows):
    return "\n".join(["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
                     + ["| " + " | ".join(c.replace("|", "/") for c in r) + " |" for r in rows])
