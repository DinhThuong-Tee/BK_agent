"""An Excel file as text, one line for each row (``A2: Giải tích | B2: 8.5 | C2: 17 (=B2*2)``), and its cells changed in the
bytes of the sheet: the look of the cell, the charts and the other sheets stay as they were.

A formula's result is what Excel last wrote. After a change the file asks Excel to count again when it is opened."""
from __future__ import annotations

import re
from bisect import bisect_left
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import cached_property
from xml.etree import ElementTree

from app.core.documents import ooxml
from app.core.documents.ooxml import Unreadable, Walk
from app.core.documents.word_slides import _relations

MAIN = ("http://schemas.openxmlformats.org/spreadsheetml/2006/main", "http://purl.oclc.org/ooxml/spreadsheetml/main")
MAX_CHARS = 1_000_000
MAX_COLUMN, MAX_ROW = 16_384, 1_048_576
_REF = re.compile(r"\$?([A-Za-z]{1,3})\$?([1-9]\d{0,6})\Z")
_NUMBER = re.compile(r"-?\d{1,15}(?:[.,]\d+)?%?\Z")
_DATE = re.compile(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})\Z")
_BUILT_IN_DATES = {14, 15, 16, 17, 22, 27, 30, 36, 45, 46, 47, 50, 57}
_BUILT_IN_PERCENTS = {9, 10}
# A formula that reaches another file, program or address: the student would send data by only opening the file.
_REACHES_OUT = re.compile(r"\[|\||://|\\\\|\b(?:WEBSERVICE|FILTERXML|IMAGE|HYPERLINK|RTD|CALL|REGISTER(?:\.ID)?|EXEC|STOCKHISTORY|IMPORT\w*|DDE\w*)\s*\(", re.IGNORECASE)


@dataclass
class Cell:
    ref: str
    start: int
    end: int
    style: int = 0
    kind: str = "n"
    value: str = ""
    formula: str | None = None
    shares: str = ""  # the cells that take their formula from this one


@dataclass
class Row:
    number: int
    start: int
    end: int
    tag: bytes
    cells: list[Cell] = field(default_factory=list)


def column(letters: str) -> int:
    number = 0
    for letter in letters.upper():
        number = number * 26 + ord(letter) - 64
    return number


def split(ref: str) -> tuple[int, int]:
    """(row, column) of "B12"; Unreadable for no cell."""
    found = _REF.match(ref.strip())
    if not found or column(found[1]) > MAX_COLUMN or int(found[2]) > MAX_ROW:
        raise Unreadable(f"«{ref}» không phải tên một ô, ví dụ B12.")
    return int(found[2]), column(found[1])


def _area(text: str) -> tuple[int, int, int, int]:
    first, _, last = text.partition(":")
    return (*split(first), *split(last or first))


class _Sheet(Walk):
    def __init__(self, xml: bytes) -> None:
        super().__init__(xml)
        self.rows: list[Row] = []
        self.merged: list[str] = []
        self.data: tuple[int, int, bytes] | None = None
        self.cell: Cell | None = None
        self.words: list[str] | None = None
        self.phonetic = 0

    def begin(self, uri, name, attributes, start):
        if uri not in MAIN:
            return
        if name == "row":
            number = int(attributes.get("r") or (self.rows[-1].number + 1 if self.rows else 1))
            self.rows.append(Row(number, start, 0, self.open[-1][3]))
        elif name == "c" and self.rows:
            row = self.rows[-1]
            ref = attributes.get("r") or f"{letters(split(row.cells[-1].ref)[1] + 1 if row.cells else 1)}{row.number}"
            self.cell = Cell(ref, start, 0, int(attributes.get("s") or 0), attributes.get("t") or "n")
        elif name == "rPh":
            self.phonetic += 1
        elif self.cell and name in ("v", "f", "t") and not self.phonetic:
            self.words = []
            if name == "f":
                self.cell.shares = attributes.get("ref") or ""
                self.cell.formula = ""
        elif name == "mergeCell":
            self.merged.append(attributes.get("ref") or "")

    def text(self, text):
        if self.words is not None:
            self.words.append(text)

    def finish(self, uri, name, start, end):
        if uri not in MAIN:
            return
        if name == "rPh":
            self.phonetic -= 1
        elif self.words is not None and self.cell and name in ("v", "f", "t"):
            if name == "f":
                self.cell.formula = "".join(self.words)
            else:
                self.cell.value += "".join(self.words)
            self.words = None
        elif name == "c" and self.cell:
            self.cell.end = end
            self.rows[-1].cells.append(self.cell)
            self.cell = None
        elif name == "row" and self.rows:
            self.rows[-1].end = end
        elif name == "sheetData":
            self.data = (start, end, tag_of(self.xml, start))


def tag_of(xml: bytes, start: int) -> bytes:
    return ooxml.tag_at(xml, start)


def letters(number: int) -> str:
    found = ""
    while number:
        number, rest = divmod(number - 1, 26)
        found = chr(65 + rest) + found
    return found


def _local(tag: str) -> str:
    return tag.rpartition("}")[2]


class Book:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.archive = ooxml.parts(data)
        related = _relations(self.archive, "xl/workbook.xml")
        root = self._tree("xl/workbook.xml")
        self.sheets: dict[str, str] = {}
        for item in root.iter():
            if _local(item.tag) == "sheet":
                part = related.get(next((value for key, value in item.attrib.items() if _local(key) == "id"), ""))
                if part and "/worksheets/" in f"/{part}":
                    self.sheets[item.get("name") or ""] = part
            elif _local(item.tag) == "workbookPr":
                self.since_1904 = item.get("date1904") in ("1", "true")
        if not self.sheets:
            raise Unreadable("Tệp Excel này không có bảng nào.")

    since_1904 = False

    def _tree(self, name: str) -> ElementTree.Element:
        try:
            return ElementTree.fromstring(ooxml.part(self.archive, name))
        except ElementTree.ParseError:
            raise Unreadable("Tệp Excel này bị hỏng.") from None

    @cached_property
    def strings(self) -> list[str]:
        if "xl/sharedStrings.xml" not in self.archive.namelist():
            return []
        found = []
        for item in self._tree("xl/sharedStrings.xml"):
            spoken = {id(node) for part in item if _local(part.tag) == "rPh" for node in part.iter()}
            found.append("".join(node.text or "" for node in item.iter() if _local(node.tag) == "t" and id(node) not in spoken))
        return found

    @cached_property
    def looks(self) -> list[str]:
        """For each style of a cell: "date", "percent" or ""."""
        if "xl/styles.xml" not in self.archive.namelist():
            return []
        root, codes, found = self._tree("xl/styles.xml"), {}, []
        for item in root.iter():
            if _local(item.tag) == "numFmt":
                codes[int(item.get("numFmtId") or 0)] = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", item.get("formatCode") or "")
        for part in root:
            if _local(part.tag) != "cellXfs":
                continue
            for item in part:
                number = int(item.get("numFmtId") or 0)
                code = codes.get(number, "")
                found.append("date" if number in _BUILT_IN_DATES or re.search(r"[dy]", code, re.IGNORECASE)
                             else "percent" if number in _BUILT_IN_PERCENTS or "%" in code else "")
        return found

    def look(self, cell: Cell) -> str:
        return self.looks[cell.style] if cell.style < len(self.looks) else ""

    def shown(self, cell: Cell) -> str:
        """The cell as the student sees it, near enough: a date as a date, not as the number of its day."""
        value = cell.value
        if cell.kind == "s":
            value = self.strings[int(value)] if value.isdigit() and int(value) < len(self.strings) else ""
        elif cell.kind == "b":
            value = "TRUE" if value == "1" else "FALSE"
        elif cell.kind == "n" and value and self.look(cell):
            try:
                number = float(value)
                if self.look(cell) == "percent":
                    value = f"{number * 100:g}%"
                else:
                    day = datetime(1904, 1, 1) if self.since_1904 else datetime(1899, 12, 30)
                    moment = day + timedelta(days=number)
                    value = moment.strftime("%d/%m/%Y" if number == int(number) else "%d/%m/%Y %H:%M")
            except (ValueError, OverflowError):
                pass
        return " ".join(value.split())

    def sheet(self, part: str) -> _Sheet:
        found = _Sheet(ooxml.part(self.archive, part))
        found.run()
        if found.data is None:
            raise Unreadable("Tệp Excel này bị hỏng.")
        return found


def text(data: bytes) -> str:
    book, lines, used = Book(data), [], 0
    for name, part in book.sheets.items():
        lines.append(f"[Bảng «{name}»]")
        for row in book.sheet(part).rows:
            cells = [(cell.ref, book.shown(cell), cell.formula) for cell in row.cells]
            line = " | ".join(f"{ref}: {value}" + (f" (={formula})" if formula else "") for ref, value, formula in cells if value or formula)
            if line:
                lines.append(line)
                used += len(line)
            if used > MAX_CHARS:
                return "\n".join([*lines, "[Bảng dài quá nên app chỉ đọc tới đây.]"])
    return "\n".join(lines)


def edited(data: bytes, cells: list[dict]) -> bytes:
    """The file with each cell {sheet, cell, value} set. The first sheet when none is named."""
    book = Book(data)
    asked: dict[str, dict[tuple[int, int], str]] = {}
    for change in cells:
        name = change.get("sheet") or next(iter(book.sheets))
        if name not in book.sheets:
            raise Unreadable(f"Tệp không có bảng «{name}»; các bảng: {', '.join(book.sheets)}.")
        asked.setdefault(name, {})[split(change["cell"])] = change["value"]
    changed: dict[str, bytes | None] = {}
    for name, values in asked.items():
        part = book.sheets[name]
        sheet = book.sheet(part)
        _refuse(book, sheet, part, name, values)
        changed[part] = _with(book, sheet, values)
    changed.update(_count_again(book))
    return ooxml.rewritten(data, changed)


def _refuse(book: Book, sheet: _Sheet, part: str, name: str, values: dict[tuple[int, int], str]) -> None:
    """Cells that cannot be set alone: Excel would call the file damaged, or show nothing of it."""
    there = {split(cell.ref): cell for row in sheet.rows for cell in row.cells}
    for row, at in values:
        ref = f"{letters(at)}{row}"
        for area in sheet.merged:
            top, left, bottom, right = _area(area)
            if top <= row <= bottom and left <= at <= right and (row, at) != (top, left):
                raise Unreadable(f"Ô {ref} của bảng «{name}» nằm trong ô gộp {area}; hãy sửa ô {letters(left)}{top}.")
    for (row, at), cell in there.items():
        if cell.shares and cell.shares != cell.ref:
            top, left, bottom, right = _area(cell.shares)
            hit = [key for key in values if top <= key[0] <= bottom and left <= key[1] <= right]
            if hit and not all((r, c) in values for r in range(top, bottom + 1) for c in range(left, right + 1)):
                if (row, at) in values or not cell.formula or "t=\"array\"" in str(sheet.xml[cell.start:cell.end]):
                    raise Unreadable(f"Ô {letters(hit[0][1])}{hit[0][0]} của bảng «{name}» dùng chung công thức với {cell.shares}; "
                                     "app chưa sửa riêng được, sinh viên sửa trong Excel.")
    for target in _relations(book.archive, part).values():
        if "/tables/" not in target:
            continue
        table = book._tree(target)
        top, left, _, right = _area(table.get("ref") or "A1")
        if table.get("headerRowCount") != "0" and any(row == top and left <= at <= right for row, at in values):
            raise Unreadable(f"Dòng {top} của bảng «{name}» là tiêu đề của một Table trong Excel nên app không sửa; sinh viên sửa trong Excel.")


def _written(book: Book, sheet: _Sheet, row: int, at: int, value: str, old: Cell | None, prefix: bytes) -> bytes:
    """The bytes of one cell with its new value and its old look."""
    ref, look = f"{letters(at)}{row}".encode(), book.look(old) if old else ""
    style = f' s="{old.style}"'.encode() if old and old.style else b""
    begin = b"<" + prefix + b'c r="' + ref + b'"' + style
    value, end = value.strip(), b"</" + prefix + b"c>"

    def number(text: str) -> bytes:
        return begin + b"><" + prefix + b"v>" + text.encode() + b"</" + prefix + b"v>" + end

    if not value:
        return begin + b"/>"
    if value.startswith("=") and len(value) > 1:
        if _REACHES_OUT.search(value):
            raise Unreadable(f"Công thức của ô {ref.decode()} gọi ra ngoài tệp nên app không ghi.")
        return begin + b"><" + prefix + b"f>" + ooxml.escaped(value[1:]) + b"</" + prefix + b"f>" + end
    day = _DATE.match(value)
    if day and look == "date":
        try:
            since = datetime(1904, 1, 1) if book.since_1904 else datetime(1899, 12, 30)
            return number(str((datetime(int(day[3]), int(day[2]), int(day[1])) - since).days))
        except ValueError:
            pass
    # "0123" and a cell whose digits were text (a student's code) stay text
    was_code = old is not None and old.kind in ("s", "str", "inlineStr") and book.shown(old).isdigit()
    if _NUMBER.match(value) and not was_code and not re.match(r"-?0\d", value) and (look == "percent" or not value.endswith("%")):
        plain = value.rstrip("%").replace(",", ".")
        return number(repr(round(float(plain) / 100, 12)) if value.endswith("%") else plain)
    return (begin + b' t="inlineStr"><' + prefix + b"is><" + prefix + b't xml:space="preserve">' + ooxml.escaped(value)
            + b"</" + prefix + b"t></" + prefix + b"is>" + end)


def _with(book: Book, sheet: _Sheet, values: dict[tuple[int, int], str]) -> bytes:
    xml, changes = sheet.xml, []
    start, end, tag = sheet.data
    name = ooxml.name_of(tag)
    prefix = name[:-len(b"sheetData")]
    numbers = [row.number for row in sheet.rows]
    fresh: dict[int, dict[int, str]] = {}
    for (number, at), value in sorted(values.items()):
        place = bisect_left(numbers, number)
        if place == len(numbers) or numbers[place] != number:
            if value.strip():
                fresh.setdefault(number, {})[at] = value
            continue
        row = sheet.rows[place]
        columns = [split(cell.ref)[1] for cell in row.cells]
        spot = bisect_left(columns, at)
        if spot < len(columns) and columns[spot] == at:
            old = row.cells[spot]
            changes.append((old.start, old.end, _written(book, sheet, number, at, value, old, prefix)))
        elif value.strip():
            made = _written(book, sheet, number, at, value, None, prefix)
            if row.tag.endswith(b"/>"):
                fresh.setdefault(-place, {})[at] = value
            else:
                where = row.cells[spot].start if spot < len(columns) else row.end - len(b"</" + prefix + b"row>")
                changes.append((where, where, made))
    for number, found in sorted(fresh.items()):
        if number <= 0 and -number < len(sheet.rows) and sheet.rows[-number].tag.endswith(b"/>"):  # a row that had only a height
            row = sheet.rows[-number]
            cells = b"".join(_written(book, sheet, row.number, at, value, None, prefix) for at, value in sorted(found.items()))
            changes.append((row.start, row.end, row.tag[:-2] + b">" + cells + b"</" + prefix + b"row>"))
            continue
        cells = b"".join(_written(book, sheet, number, at, value, None, prefix) for at, value in sorted(found.items()))
        made = b"<" + prefix + b'row r="' + str(number).encode() + b'">' + cells + b"</" + prefix + b"row>"
        after = bisect_left(numbers, number)
        if tag.endswith(b"/>"):
            changes.append((end, end, made))
        else:
            where = sheet.rows[after].start if after < len(sheet.rows) else end - len(b"</" + name + b">")
            changes.append((where, where, made))
    if tag.endswith(b"/>"):  # an empty sheet: its one tag becomes two around the new rows
        rows = b"".join(new for _, _, new in changes)
        changes = [(start, end, tag[:-2] + b">" + rows + b"</" + name + b">")]
    return ooxml.spliced(xml, changes)


def _count_again(book: Book) -> dict[str, bytes | None]:
    """Excel counts every formula when it opens the file; its own list of formulas goes, as it may name a cell that has none
    now, and Excel then calls the file damaged."""
    xml = ooxml.part(book.archive, "xl/workbook.xml")
    found = re.search(rb"<((?:\w+:)?)calcPr\b[^>]*>", xml)
    if found:
        tag = re.sub(rb"\sfullCalcOnLoad=([\"'])[^\"']*\1", b"", found[0])
        tag = re.sub(rb"(<(?:\w+:)?calcPr)", rb'\1 fullCalcOnLoad="1"', tag, count=1)
        changed: dict[str, bytes | None] = {"xl/workbook.xml": xml[:found.start()] + tag + xml[found.end():]}
    else:
        before = list(re.finditer(rb"</((?:\w+:)?)(?:sheets|functionGroups|externalReferences|definedNames)>", xml))  # it comes after these
        changed = {}
        if before:
            at = before[-1].end()
            changed["xl/workbook.xml"] = xml[:at] + b"<" + before[-1][1] + b'calcPr fullCalcOnLoad="1"/>' + xml[at:]
    if "xl/calcChain.xml" in book.archive.namelist():
        changed["xl/calcChain.xml"] = None
        for name in ("[Content_Types].xml", "xl/_rels/workbook.xml.rels"):
            changed[name] = re.sub(rb"<(?:\w+:)?(?:Override|Relationship)\b[^>]*calcChain\.xml[^>]*/>", b"", ooxml.part(book.archive, name))
    return changed
