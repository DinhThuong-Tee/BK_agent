"""Text of the old Office files (.doc, .ppt, .xls of Word, PowerPoint and Excel 97-2003), standard library only.

These are OLE2 compound files ([MS-CFB]) holding [MS-DOC], [MS-PPT] and [MS-XLS] records. Only text is read: no macro,
link or embedded object is opened. Anything unreadable is a ``LegacyError`` whose message is for the student.
``from_tcvn3`` turns the text of the old Vietnamese fonts (.VnTime…) into Unicode: such a file holds "®¹i häc" for "đại học".
"""
from __future__ import annotations

import re
import struct
from html.parser import HTMLParser

MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
MAX_STREAM = 100 * 1024 * 1024
LOCKED = "Tệp có mật khẩu. Hãy bỏ mật khẩu rồi gửi lại."


class LegacyError(ValueError):
    """The file cannot be read; the message says what to do."""


def _u16(data: bytes, at: int) -> int:
    return struct.unpack_from("<H", data, at)[0]


def _u32(data: bytes, at: int) -> int:
    return struct.unpack_from("<I", data, at)[0]


def streams(data: bytes) -> dict[str, bytes]:
    """The streams of the root storage by name; those of embedded objects are left out."""
    try:
        return _streams(data)
    except (struct.error, IndexError) as exc:
        raise LegacyError("Tệp Office cũ không hợp lệ hoặc đã hỏng.") from exc


def _streams(data: bytes) -> dict[str, bytes]:
    if not data.startswith(MAGIC) or len(data) < 512:
        raise LegacyError("Tệp Office cũ không hợp lệ hoặc đã hỏng.")
    size, mini_size, cutoff = 1 << _u16(data, 30), 1 << _u16(data, 32), _u32(data, 56)
    if size not in (512, 4096):
        raise LegacyError("Tệp Office cũ không hợp lệ hoặc đã hỏng.")
    block = lambda number: data[(number + 1) * size:(number + 2) * size]
    most = len(data) // size + 1

    def chain(start: int, table: list[int]) -> list[int]:
        found, number = [], start
        while number < 0xFFFFFFFA:
            if number >= len(table) or len(found) > len(table):
                raise LegacyError("Tệp Office cũ đã hỏng.")
            found.append(number)
            number = table[number]
        return found

    difat = list(struct.unpack_from("<109I", data, 76))
    following, seen = _u32(data, 68), 0
    while following < 0xFFFFFFFA and seen < most:
        sector = block(following)
        numbers = struct.unpack(f"<{len(sector) // 4}I", sector)
        difat += numbers[:-1]
        following, seen = numbers[-1], seen + 1
    fat: list[int] = []
    for number in difat:
        if number < 0xFFFFFFFA:
            sector = block(number)
            fat += struct.unpack(f"<{len(sector) // 4}I", sector)
    read = lambda start: b"".join(block(number) for number in chain(start, fat))
    directory = read(_u32(data, 48))
    entries = []
    for at in range(0, len(directory) - 127, 128):
        length = _u16(directory, at + 64)
        name = directory[at:at + max(0, length - 2)].decode("utf-16-le", "replace") if length <= 64 else ""
        left, right, child = struct.unpack_from("<3I", directory, at + 68)
        entries.append((name, directory[at + 66], left, right, child, _u32(directory, at + 116), _u32(directory, at + 120)))
    if not entries:
        raise LegacyError("Tệp Office cũ đã hỏng.")
    root = entries[0]
    mini = read(root[5]) if root[5] < 0xFFFFFFFA else b""
    raw = read(_u32(data, 60)) if _u32(data, 60) < 0xFFFFFFFA else b""
    mini_fat = list(struct.unpack(f"<{len(raw) // 4}I", raw))
    found, waiting, visited = {}, [root[4]], set()
    while waiting:
        index = waiting.pop()
        if index >= len(entries) or index in visited:
            continue
        visited.add(index)
        name, kind, left, right, _, start, length = entries[index]
        waiting += [left, right]
        if kind != 2 or length > MAX_STREAM:
            continue
        if not length:
            found[name] = b""
        elif length < cutoff:
            found[name] = b"".join(mini[number * mini_size:(number + 1) * mini_size] for number in chain(start, mini_fat))[:length]
        else:
            found[name] = read(start)[:length]
    return found


def kind_of(data: bytes) -> str | None:
    """"doc", "ppt" or "xls" by what the compound file holds, whatever its name says."""
    names = streams(data)
    if "EncryptedPackage" in names:  # a .docx/.xlsx with a password is an OLE2 file too
        raise LegacyError(LOCKED)
    return ("doc" if "WordDocument" in names else "ppt" if "PowerPoint Document" in names
            else "xls" if "Workbook" in names or "Book" in names else None)


# --- Word ---------------------------------------------------------------------------------------------------------

_DOC_SIGNS = {"\r": "\n", "\x07": "\t", "\x0b": "\n", "\x0c": "\n", "\x1e": "-", "\x1f": "\xad"}


def doc_text(data: bytes) -> str:
    try:
        return _doc_text(streams(data))
    except (struct.error, IndexError, KeyError) as exc:
        raise LegacyError("Không đọc được tệp Word cũ này. Hãy mở bằng Word, lưu lại thành .docx rồi gửi lại.") from exc


def _doc_text(files: dict[str, bytes]) -> str:
    main = files["WordDocument"]
    flags = _u16(main, 0x0A)
    if flags & 0x0100:
        raise LegacyError(LOCKED)
    if _u16(main, 0) != 0xA5EC or _u16(main, 2) < 0x00C1:
        raise LegacyError("Tệp Word quá cũ (trước Word 97). Hãy lưu lại thành .docx rồi gửi lại.")
    table = files["1Table" if flags & 0x0200 else "0Table"]
    start, length = _u32(main, 0x01A2), _u32(main, 0x01A6)
    pieces = table[start:start + length]
    at = 0
    while pieces[at] == 1:  # property changes come before the piece table
        at += 3 + _u16(pieces, at + 1)
    if pieces[at] != 2:
        raise KeyError("piece table")
    size, at = _u32(pieces, at + 1), at + 5
    count = (size - 4) // 12
    positions = struct.unpack_from(f"<{count + 1}I", pieces, at)
    wanted = _u32(main, 0x4C) + _u32(main, 0x50)  # the body, then the footnotes; not headers, comments or text boxes
    parts = []
    for index in range(count):
        first, last = positions[index], min(positions[index + 1], wanted)
        if last <= first:
            continue
        where = _u32(pieces, at + 4 * (count + 1) + 8 * index + 2)
        if where & 0x40000000:
            begin = (where & 0x3FFFFFFF) // 2
            parts.append(main[begin:begin + last - first].decode("cp1252", "replace"))
        else:
            parts.append(main[where:where + 2 * (last - first)].decode("utf-16-le", "replace"))
    out, fields = [], []  # a field: \x13 its code \x14 the text it shows \x15; fields may hold fields
    for letter in "".join(parts).replace("\x07\x07", "\r"):  # the end of a table row (or an empty cell)
        if letter == "\x13":
            fields.append("code")
        elif letter == "\x14" and fields:
            fields[-1] = "text"
        elif letter == "\x15" and fields:
            fields.pop()
        elif "code" not in fields:
            out.append(_DOC_SIGNS.get(letter, letter if letter >= " " or letter == "\t" else ""))
    return "\n".join(line.strip() for line in "".join(out).split("\n") if line.strip())


# --- PowerPoint ---------------------------------------------------------------------------------------------------

def _records(data: bytes, at: int, end: int):
    """(version and instance, type, body start, body end) of the records between two offsets."""
    while at + 8 <= end:
        head, kind, length = struct.unpack_from("<HHI", data, at)
        yield head, kind, at + 8, min(at + 8 + length, end)
        at += 8 + length


def _slide_texts(data: bytes, at: int, end: int, depth: int = 0) -> list[str]:
    found = []
    for head, kind, first, last in _records(data, at, end):
        if kind == 4000:
            found.append(data[first:last].decode("utf-16-le", "replace"))
        elif kind == 4008:
            found.append(data[first:last].decode("latin-1"))
        elif head & 0xF == 0xF and depth < 12:
            found += _slide_texts(data, first, last, depth + 1)
    return found


def ppt_slides(data: bytes) -> list[str]:
    """The text of each slide, in the order they are shown."""
    try:
        return _ppt_slides(streams(data))
    except (struct.error, IndexError, KeyError) as exc:
        raise LegacyError("Không đọc được tệp PowerPoint cũ này. Hãy mở bằng PowerPoint, lưu lại thành .pptx rồi gửi lại.") from exc


def _ppt_slides(files: dict[str, bytes]) -> list[str]:
    show, user = files["PowerPoint Document"], files["Current User"]
    if _u32(user, 12) == 0xF3D1C4DF:
        raise LegacyError(LOCKED)
    edit, places, document, seen = _u32(user, 16), {}, None, set()
    while edit and edit not in seen:  # the newest save first: its objects replace those of the older ones
        seen.add(edit)
        previous, listed, reference = struct.unpack_from("<3I", show, edit + 16)
        document = reference if document is None else document
        at, end = listed + 8, listed + 8 + _u32(show, listed + 4)
        while at < end:
            packed = _u32(show, at)
            first, count = packed & 0xFFFFF, packed >> 20
            for index in range(count):
                places.setdefault(first + index, _u32(show, at + 4 + 4 * index))
            at += 4 + 4 * count
        edit = previous
    body = lambda place: (place + 8, place + 8 + _u32(show, place + 4))
    slides = []
    for head, kind, first, last in _records(show, *body(places[document])):
        if kind != 4080 or head >> 4:  # the slide list; instances 1 and 2 are the masters and the notes
            continue
        for _, inner, start, stop in _records(show, first, last):
            if inner == 1011:
                place = places.get(_u32(show, start))
                slides.append([[], _slide_texts(show, *body(place)) if place is not None else []])
            elif slides and inner == 4000:
                slides[-1][0].append(show[start:stop].decode("utf-16-le", "replace"))
            elif slides and inner == 4008:
                slides[-1][0].append(show[start:stop].decode("latin-1"))
    pages = []
    for outline, drawn in slides:
        texts = [*outline, *(text for text in drawn if text not in outline)]
        lines = [line.strip() for text in texts for line in re.split(r"[\r\n\x0b]", text)]
        pages.append("\n".join(line for line in lines if line and line != "*"))  # "*": a slide number or date field
    return pages


# --- Excel --------------------------------------------------------------------------------------------------------

class _Strings:
    """The shared strings: one record cut into CONTINUE records, where a cut inside a text repeats its width byte."""

    def __init__(self, blocks: list[bytes]):
        self.blocks, self.block, self.at = blocks, 0, 0

    def take(self, count: int) -> bytes:
        out = b""
        while count:
            left = self.blocks[self.block][self.at:self.at + count]
            if not left:
                self.block, self.at = self.block + 1, 0
                continue
            out, self.at, count = out + left, self.at + len(left), count - len(left)
        return out

    def text(self) -> str:
        length, flags = struct.unpack("<HB", self.take(3))
        runs = _u16(self.take(2), 0) if flags & 8 else 0
        extra = _u32(self.take(4), 0) if flags & 4 else 0
        wide, parts = flags & 1, []
        while length:
            if self.at >= len(self.blocks[self.block]):
                self.block, self.at = self.block + 1, 0
                wide = self.take(1)[0] & 1
            count = min(length, (len(self.blocks[self.block]) - self.at) // (2 if wide else 1))
            if not count:
                raise IndexError("shared string")
            parts.append(self.take(count * (2 if wide else 1)).decode("utf-16-le" if wide else "latin-1", "replace"))
            length -= count
        self.take(4 * runs + extra)
        return "".join(parts)


def _short_text(body: bytes, at: int) -> str:
    length, flags = struct.unpack_from("<HB", body, at)
    return (body[at + 3:at + 3 + 2 * length].decode("utf-16-le", "replace") if flags & 1
            else body[at + 3:at + 3 + length].decode("latin-1"))


def _number(value: float) -> str:
    return str(int(value)) if value == int(value) and abs(value) < 1e15 else f"{value:.15g}"  # as Excel shows it: 8.2, not 8.1999999999999993


def _rk(packed: int) -> float:
    value = float(struct.unpack("<i", struct.pack("<I", packed))[0] >> 2) if packed & 2 else struct.unpack("<d", struct.pack("<Q", (packed & 0xFFFFFFFC) << 32))[0]
    return value / 100 if packed & 1 else value


def xls_sheets(data: bytes) -> list[tuple[str, list[list[str]]]]:
    """(name, text rows) of each worksheet Excel shows, like ``timetable.read_sheets``."""
    try:
        return _xls_sheets(streams(data))
    except (struct.error, IndexError, KeyError, ValueError, OverflowError) as exc:
        if isinstance(exc, LegacyError):
            raise
        raise LegacyError("Không đọc được tệp Excel cũ này. Hãy mở bằng Excel, lưu lại thành .xlsx rồi gửi lại.") from exc


def _xls_sheets(files: dict[str, bytes]) -> list[tuple[str, list[list[str]]]]:
    if "Workbook" not in files:
        raise LegacyError("Tệp Excel quá cũ (trước Excel 97). Hãy lưu lại thành .xlsx rồi gửi lại.")
    book = files["Workbook"]

    def records(at: int):
        while at + 4 <= len(book):
            kind, length = struct.unpack_from("<HH", book, at)
            yield kind, book[at + 4:at + 4 + length]
            if kind == 0x0A:
                return
            at += 4 + length

    sheets, blocks, previous = [], [], None
    for kind, body in records(0):
        if kind == 0x2F:
            raise LegacyError(LOCKED)
        if kind == 0x85 and body[5] == 0 and (not sheets or not body[4] & 3):  # a worksheet (not a chart or a macro
            name = body[8:8 + body[6] * (2 if body[7] & 1 else 1)]             # sheet) that is not hidden
            sheets.append((name.decode("utf-16-le" if body[7] & 1 else "latin-1", "replace"), _u32(body, 0)))
        if kind == 0xFC or (kind == 0x3C and previous == 0xFC):
            blocks.append(body)
            kind = 0xFC
        previous = kind
    if not sheets:
        raise KeyError("sheet")
    shared = []
    if blocks:
        count = _u32(blocks[0], 4)
        source = _Strings([blocks[0][8:], *blocks[1:]])
        shared = [source.text() for _ in range(count)]
    return [(name, _xls_rows(records(at), shared)) for name, at in sheets]


def _xls_rows(records, shared: list[str]) -> list[list[str]]:
    cells: dict[int, dict[int, str]] = {}
    formula = None

    def put(row: int, column: int, text: str) -> None:
        cells.setdefault(row, {})[column] = " ".join(text.split())

    for kind, body in records:
        if kind == 0x207 and formula:  # the text a formula gave, after the formula
            put(*formula, _short_text(body, 0))
        if kind not in (0xFD, 0x204, 0xD6, 0x203, 0x27E, 0xBD, 0x06, 0x205):
            continue
        row, column = struct.unpack_from("<HH", body, 0)
        if kind == 0xFD:
            put(row, column, shared[_u32(body, 6)])
        elif kind in (0x204, 0xD6):
            put(row, column, _short_text(body, 6))
        elif kind == 0x203:
            put(row, column, _number(struct.unpack_from("<d", body, 6)[0]))
        elif kind == 0x27E:
            put(row, column, _number(_rk(_u32(body, 6))))
        elif kind == 0xBD:
            for index in range((len(body) - 6) // 6):
                put(row, column + index, _number(_rk(_u32(body, 6 + 6 * index))))
        elif kind == 0x205:
            put(row, column, ("TRUE" if body[6] else "FALSE") if not body[7] else "")
        elif body[12:14] == b"\xff\xff":  # a formula giving text (next record), a truth value or an error
            formula = (row, column) if body[6] == 0 else None
            if body[6] == 1:
                put(row, column, "TRUE" if body[8] else "FALSE")
        else:
            put(row, column, _number(struct.unpack_from("<d", body, 6)[0]))
    return [[cells[row].get(column, "") for column in range(max(cells[row]) + 1)] for row in sorted(cells)]


# --- A web page saved as .doc or .xls -----------------------------------------------------------------------------

class _Page(HTMLParser):
    BREAKS = {"p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4", "table"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.text, self.skipped, self.cell = [], [], 0, None

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skipped += 1
        elif tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th"):
            self.cell = []
        if tag in self.BREAKS:
            self.text.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skipped = max(0, self.skipped - 1)
        elif tag in ("td", "th") and self.cell is not None:
            if not self.rows:
                self.rows.append([])
            self.rows[-1].append(" ".join("".join(self.cell).split()))
            self.cell = None
            self.text.append("\t")

    def handle_data(self, data):
        if not self.skipped:
            self.text.append(data)
            if self.cell is not None:
                self.cell.append(data)


def is_page(data: bytes) -> bool:
    """Whether the file is HTML: many sites export a table as a web page named .xls (or .doc)."""
    return re.match(rb"\s*(?:<\?xml[^>]*>\s*)?(?:<!--.*?-->\s*)?<(?:!doctype html|html|head|meta|table|body|style|div)\b", data.lstrip(b"\xef\xbb\xbf")[:4000], re.I | re.S) is not None


def read_page(data: bytes) -> tuple[str, list[list[str]]]:
    """(text, table rows) of such a page."""
    try:
        source = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        source = data.decode("cp1258", "replace")
    page = _Page()
    page.feed(source)
    lines = [" ".join(line.split()) for line in "".join(page.text).split("\n")]
    return "\n".join(line for line in lines if line), [row for row in page.rows if any(row)]


# --- Old Vietnamese fonts -----------------------------------------------------------------------------------------

_TCVN3 = dict(zip(
    [*range(0xA1, 0xAF), *range(0xB5, 0xBA), *range(0xBB, 0xBF), *range(0xC6, 0xCD), *range(0xCE, 0xD9), *range(0xDC, 0xE0),
     *range(0xE1, 0xF0), *range(0xF1, 0xFF)],
    "ĂÂÊÔƠƯĐăâêôơưđ" "àảãáạ" "ằẳẵắ" "ặầẩẫấậè" "ẻẽéẹềểễếệìỉ" "ĩíịò" "ỏõóọồổỗốộờởỡớợù" "ủũúụừửữứựỳỷỹýỵ", strict=True))
_SIGNS = "®¹¸µ¶·¨©ª«¬\xad"  # letters of those fonts that Vietnamese and English text hardly uses


def from_tcvn3(text: str) -> str:
    """Unicode for text written with a TCVN3 font; any other text unchanged, without its soft hyphens (invisible, but the
    letter ư of those fonts)."""
    inside = re.findall(rf"(?<=[A-Za-z])[{_SIGNS}]|[{_SIGNS}](?=[A-Za-z])", text)  # in a word: not "© 2026" or "®"
    letters = sum(letter.isalpha() for letter in text)
    if len(set(inside)) < 3 or len(inside) < 0.02 * letters or re.search("[đĐơƠưƯạ-ỹ]", text):
        return text.replace("\xad", "")
    return text.translate(_TCVN3)
