"""A web page or a PDF of the school as Markdown, and that Markdown as the passages the search reads.

Only the standard library reads the HTML: the packaged app has no HTML package. A scanned page is read by the local
Tesseract when it has Vietnamese, or else by the student's own OCR model; a passage read that way says so, since numbers
may be wrong.
"""
from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Callable

from app.core.documents import pdf
from app.core.documents.ooxml import Unreadable
from mcp_servers.services.document_reader import ocr

PASSAGE_CHARS = 1500
MAX_OCR_PAGES = 40
PAGE_WIDTH = 1700
FEW_LETTERS = 40  # a page with less text than this is a picture of a page
SCANNED_NOTE = "Đọc từ ảnh chụp (OCR), số và bảng có thể sai: hãy xem bản gốc."
NO_OCR = ("Đây là bản quét (ảnh chụp trang giấy) mà máy này chưa có công cụ đọc chữ tiếng Việt trong ảnh. Bấm «Tải công cụ "
          "đọc ảnh» ở trang này rồi thêm lại, hoặc thêm một model OCR ở Cài đặt model.")
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_SKIP = {"script", "style", "noscript", "template", "nav", "header", "footer", "aside", "form", "svg", "select", "button"}
_BLOCK = {"p", "div", "section", "article", "li", "ul", "ol", "table", "blockquote", "pre", "figure", "body", "main"}
_HEADING = {f"h{level}" for level in range(1, 7)}


class _Node:
    def __init__(self, tag: str, attrs: dict, parent: "_Node | None") -> None:
        self.tag, self.attrs, self.parent, self.children = tag, attrs, parent, []


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = self.here = _Node("", {}, None)

    def handle_starttag(self, tag, attrs):
        # A new row, cell, item or paragraph closes the one left open.
        closes = {"tr": ("tr", "td", "th"), "td": ("td", "th"), "th": ("td", "th"), "li": ("li",), "p": ("p",)}.get(tag, ())
        while self.here.tag in closes:
            self.here = self.here.parent
        node = _Node(tag, {key: value or "" for key, value in attrs}, self.here)
        self.here.children.append(node)
        if tag not in _VOID:
            self.here = node

    def handle_endtag(self, tag):
        node = self.here
        while node.parent is not None and node.tag != tag:
            node = node.parent
        if node.tag == tag:
            self.here = node.parent

    def handle_data(self, data):
        self.here.children.append(data)


def parse(html: str) -> _Node:
    tree = _Tree()
    tree.feed(html)
    tree.close()
    return tree.root


def walk(node: _Node):
    """Every element under ``node``, in document order."""
    pending = [node]
    while pending:
        current = pending.pop()
        yield current
        pending += [child for child in reversed(current.children) if isinstance(child, _Node)]


def _inline(node) -> str:
    pieces, pending = [], [node]
    while pending:
        current = pending.pop()
        if isinstance(current, str):
            pieces.append(current)
        elif current.tag not in _SKIP:
            if current.tag == "br" or current.tag in _BLOCK:
                pieces.append(" ")
            pending += reversed(current.children)
    return " ".join("".join(pieces).split())


def _span(node: _Node, name: str) -> int:
    try:
        return max(1, min(int(node.attrs.get(name, 1)), 40))
    except ValueError:
        return 1


def _table(node: _Node) -> str:
    """A real Markdown table; a merged cell is repeated on every row and column it covers (the corpus rule)."""
    rows = [[cell for cell in row.children if isinstance(cell, _Node) and cell.tag in ("td", "th")]
            for row in walk(node) if row.tag == "tr"]
    grid: list[dict[int, str]] = [{} for _ in rows]
    for at, cells in enumerate(rows):
        column = 0
        for cell in cells:
            while column in grid[at]:
                column += 1
            text = _inline(cell).replace("|", "\\|") or "—"
            for down in range(min(_span(cell, "rowspan"), len(rows) - at)):
                for across in range(_span(cell, "colspan")):
                    grid[at + down][column + across] = text
            column += _span(cell, "colspan")
    width = max((max(row) + 1 for row in grid if row), default=0)
    lines = ["| " + " | ".join(row.get(column, "—") for column in range(width)) + " |" for row in grid if row]
    if lines:
        lines.insert(1, "|" + " --- |" * width)
    return "\n".join(lines)


def markdown(node: _Node) -> str:
    blocks: list[str] = []
    line: list[str] = []

    def flush() -> None:
        text = " ".join("".join(line).split())
        line.clear()
        if text:
            blocks.append(text)

    def visit(current, depth: int) -> None:
        if isinstance(current, str):
            line.append(current)
            return
        if current.tag in _SKIP or depth > 200:
            return
        if current.tag == "table":
            flush()
            if any(inner.tag == "table" for inner in walk(current) if inner is not current):
                for child in current.children:  # a table used for layout: its cells, not one huge row
                    visit(child, depth + 1)
                flush()
            else:
                blocks.append(_table(current))
            return
        if current.tag in _HEADING:
            flush()
            text = _inline(current)
            if text:
                blocks.append(f"## {text}")
            return
        if current.tag in _BLOCK or current.tag in ("br", "tr"):
            flush()
        if current.tag == "li":
            line.append("- ")
        for child in current.children:
            visit(child, depth + 1)
        if current.tag in _BLOCK or current.tag == "tr":
            flush()

    visit(node, 0)
    flush()
    return "\n\n".join(block for block in blocks if block and block != "-")


def _read_picture(picture: bytes) -> str:
    """One page as text: the local Tesseract if it has Vietnamese, else the student's OCR model."""
    executable = ocr._tesseract()
    try:
        if executable and "vie" in ocr.languages(executable):
            return ocr.read_image_bytes(picture, allow_remote=True)  # remote only for a poor reading, if configured
        if ocr.vision_configured():
            return ocr._read_remotely(picture)
    except Exception as exc:  # noqa: BLE001 - HTTPException of the OCR service, or a model failure
        raise Unreadable(str(getattr(exc, "detail", "") or "Không đọc được trang quét này.")) from None
    raise Unreadable(NO_OCR)


def pdf_text(data: bytes, tell: Callable[[str], None] = lambda _: None) -> tuple[str, bool]:
    """The text of a PDF and whether any page was read from its picture."""
    count = pdf.pages(data)
    try:
        found = pdf.text(data)
    except Unreadable as failure:
        if str(failure) != pdf.SCANNED:
            raise
        found = ""
    parts = re.split(r"(?m)^\[Trang (\d+)\]$", found)
    by_page = {int(number) - 1: text.strip() for number, text in zip(parts[1::2], parts[2::2])}
    read, scanned = [], 0
    for number in range(min(count, pdf.MAX_PAGES)):
        text = by_page.get(number, "")
        if len("".join(text.split())) < FEW_LETTERS:
            if scanned >= MAX_OCR_PAGES:
                read.append(f"[Chỉ đọc {MAX_OCR_PAGES} trang quét đầu.]")
                break
            tell(f"Đang đọc ảnh trang {number + 1}/{count}…")
            seen = _read_picture(pdf.picture(data, number, PAGE_WIDTH)).strip()
            if seen:
                scanned += 1
                text = seen
        read.append(text)
    return "\n\n".join(piece for piece in read if piece), scanned > 0


ATTACHMENT = "## Tệp đính kèm: "  # starts the text of one attached file


def file_label(name: str) -> str:
    """A file's name as the headings of its passages hold it."""
    return " ".join(name.split())[:80]


_ARTICLE = re.compile(r"^(?:#{1,6}\s*)?((?:Điều|CHƯƠNG|Chương|PHỤ LỤC|Phụ lục)\s+[\dIVXLC]+\b.{0,120})$")


def passages(title: str, text: str, note: str) -> str:
    """``text`` as the Markdown file of the user corpus: parts of at most PASSAGE_CHARS, each under its own heading
    (title and article) and ``note``, cut between lines so that a table row stays whole. Under an attachment every heading
    names the file: «Điều 3» of a decree is not «Điều 3» of the page or of the next file."""
    title = " ".join(title.split())[:150]
    parts: list[tuple[str, list[str]]] = [("", [])]
    file = ""
    for line in text.splitlines():
        line = line.rstrip()
        if line.startswith(ATTACHMENT):
            file = file_label(line.removeprefix(ATTACHMENT))
            parts.append((f"Tệp đính kèm: {file}", []))
            continue
        heading = _ARTICLE.match(line) or re.match(r"^#{1,6}\s+(.*)$", line)
        if heading:
            named = " ".join(heading[1].split())[:120]
            parts.append((f"{file}: {named}" if file else named, []))
        else:
            while len(line) > PASSAGE_CHARS:
                cut = line.rfind(" ", 0, PASSAGE_CHARS)
                cut = cut if cut > 0 else PASSAGE_CHARS
                parts[-1][1].append(line[:cut])
                line = line[cut:].strip()
            parts[-1][1].append(line)
    written = []
    for heading, lines in parts:
        chunks: list[list[str]] = [[]]
        size, head = 0, []
        for line in lines:
            if line.startswith("|") and len(head) < 2:
                head.append(line)
            elif not line.startswith("|") and line:
                head = []
            if size + len(line) > PASSAGE_CHARS and chunks[-1]:
                chunks.append(list(head) if line.startswith("|") and line not in head else [])
                size = sum(map(len, chunks[-1]))
            chunks[-1].append(line)
            size += len(line) + 1
        for chunk in chunks:
            body = "\n".join(chunk).strip()
            if body:
                written.append((heading, body))
    out = []
    for number, (heading, body) in enumerate(written, 1):
        name = f"{title} — {heading}" if heading else title if len(written) == 1 else f"{title} (phần {number})"
        out.append(f"## {name}\n\n> {note}\n\n{body}")
    return "\n\n".join(out) + "\n"
