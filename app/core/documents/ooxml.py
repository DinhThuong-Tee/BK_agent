"""The parts of an Office file (a zip of XML) and the text of their paragraphs, with where each word is in the bytes.

An edit is made as splices of the bytes (``spliced``): a library that reads the XML and writes it again loses what it does
not know (charts, equations, the settings of a newer Word). No macro runs, no address in the file is opened, and a part
with a DOCTYPE is refused, so entities cannot be used to fill the memory.
"""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from xml.parsers import expat

MAX_MEMBERS = 5_000
MAX_UNPACKED = 300 * 1024 * 1024
MAX_PART = 30 * 1024 * 1024
OLD_OFFICE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # an old format, or a new one locked with a password
_TAG = re.compile(rb"<(?:[^>\"']|\"[^\"]*\"|'[^']*')*>")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]")
_WORD = ("http://schemas.openxmlformats.org/wordprocessingml/2006/main", "http://purl.oclc.org/ooxml/wordprocessingml/main")
_DRAWING = ("http://schemas.openxmlformats.org/drawingml/2006/main", "http://purl.oclc.org/ooxml/drawingml/main")
_FALLBACK = "http://schemas.openxmlformats.org/markup-compatibility/2006 Fallback"


class Unreadable(Exception):
    """The file cannot be read or changed as asked; the message is for the model and the student."""


def parts(data: bytes) -> zipfile.ZipFile:
    if data.startswith(OLD_OFFICE):
        raise Unreadable("Tệp có mật khẩu hoặc là định dạng Office cũ, nên app không mở được.")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        members = archive.infolist()
    except (zipfile.BadZipFile, ValueError, OSError):
        raise Unreadable("Tệp Office này bị hỏng hoặc không đúng định dạng.") from None
    if len(members) > MAX_MEMBERS or sum(item.file_size for item in members) > MAX_UNPACKED:
        raise Unreadable("Tệp Office này quá lớn sau khi giải nén.")
    return archive


def part(archive: zipfile.ZipFile, name: str) -> bytes:
    """One XML part as UTF-8. Unreadable when it is missing, too large or not plain XML."""
    try:
        if archive.getinfo(name).file_size > MAX_PART:
            raise Unreadable("Nội dung của tệp Office này quá lớn.")
        xml = archive.read(name)
    except (KeyError, zipfile.BadZipFile, RuntimeError, OSError, NotImplementedError, EOFError):
        raise Unreadable("Tệp Office này thiếu phần nội dung hoặc bị hỏng.") from None
    except Exception as failure:  # zlib.error: a part cut short
        if type(failure).__name__ != "error":
            raise
        raise Unreadable("Tệp Office này bị hỏng.") from None
    if xml.startswith((b"\xff\xfe", b"\xfe\xff")):
        xml = re.sub(rb"encoding=(['\"])[^'\"]*\1", b'encoding="UTF-8"', xml.decode("utf-16").encode("utf-8"), count=1)
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
        raise Unreadable("Tệp Office này có nội dung lạ nên app không mở.")
    return xml


def rewritten(data: bytes, changed: dict[str, bytes | None]) -> bytes:
    """The file with these parts replaced (None: taken out); every other part as it was, in the same order."""
    out = io.BytesIO()
    with parts(data) as source, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            content = changed.get(item.filename, b"") if item.filename in changed else source.read(item)
            if content is not None:
                target.writestr(item, content, compress_type=item.compress_type if item.compress_type == zipfile.ZIP_STORED else zipfile.ZIP_DEFLATED)
    return out.getvalue()


def spliced(xml: bytes, changes: list[tuple[int, int, bytes]]) -> bytes:
    """``xml`` with each [start, end) replaced; changes at one place keep their order."""
    out, at = [], 0
    for start, end, new in sorted(changes, key=lambda change: change[0]):
        if start < at:
            raise Unreadable("Hai chỗ sửa chồng lên nhau; gộp thành một.")
        out += [xml[at:start], new]
        at = end
    return b"".join([*out, xml[at:]])


def escaped(text: str) -> bytes:
    if _CONTROL.search(text):
        raise Unreadable("Chữ mới có ký tự không ghi được vào tệp.")
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").encode("utf-8")


def tag_at(xml: bytes, start: int) -> bytes:
    """The whole tag that begins at ``start``."""
    found = _TAG.match(xml, start)
    if not found:
        raise Unreadable("Nội dung tệp Office này không hợp lệ.")
    return found[0]


def name_of(tag: bytes) -> bytes:
    return re.match(rb"</?([^\s/>]+)", tag)[1]


class Walk:
    """expat over one part: ``begin(uri, name, attributes, start)`` and ``finish(uri, name, start, end)`` with the bytes of
    each element; ``text`` with the characters. A subclass overrides what it needs."""

    def __init__(self, xml: bytes) -> None:
        self.xml = xml
        self.open: list[tuple[str, str, int, bytes]] = []
        self.skipping = 0  # inside mc:Fallback: the same words once more, for a Word of before 2010
        self._parser = parser = expat.ParserCreate(namespace_separator=" ")
        parser.buffer_text = True
        parser.ordered_attributes = False
        parser.StartElementHandler, parser.EndElementHandler, parser.CharacterDataHandler = self._start, self._end, self._text

    def run(self) -> None:
        try:
            self._parser.Parse(self.xml, True)
        except expat.ExpatError:
            raise Unreadable("Nội dung tệp Office này không hợp lệ.") from None

    def _start(self, name: str, attributes: dict) -> None:
        start = self._parser.CurrentByteIndex
        uri, _, local = name.rpartition(" ")
        self.open.append((uri, local, start, tag_at(self.xml, start)))
        if name == _FALLBACK or self.skipping:
            self.skipping += 1
            return
        self.begin(uri, local, attributes, start)

    def _end(self, name: str) -> None:
        uri, local, start, tag = self.open.pop()
        if self.skipping:
            self.skipping -= 1
            return
        here = self._parser.CurrentByteIndex
        end = start + len(tag) if tag.endswith(b"/>") else here + len(tag_at(self.xml, here))
        self.finish(uri, local, start, end)

    def _text(self, text: str) -> None:
        if not self.skipping:
            self.text(text)

    def begin(self, uri: str, name: str, attributes: dict, start: int) -> None: ...
    def finish(self, uri: str, name: str, start: int, end: int) -> None: ...
    def text(self, text: str) -> None: ...


@dataclass
class Piece:
    """A stretch of text with one look, or a tab or line break (``fixed``), with the bytes of its element."""
    start: int
    end: int
    text: str
    look: bytes  # the run's properties (bold, size, colour), to give the same to new text
    fixed: bool = False


@dataclass
class Paragraph:
    start: int
    tag: bytes            # "w:p", as this file writes it
    end: int = 0
    look: bytes = b""     # its properties
    pieces: list[Piece] = field(default_factory=list)
    holds_more: bool = False   # a picture, the end of a section…: never taken out with its words
    alone: bool = False        # in a table cell or a text box, which must keep a paragraph

    @property
    def text(self) -> str:
        return "".join(piece.text for piece in self.pieces)


class _Paragraphs(Walk):
    MORE = {"drawing", "pict", "object", "sectPr", "fldChar", "footnoteReference", "endnoteReference", "commentReference", "bookmarkStart", "oMath"}
    KEEP_ONE = {"tc", "txBody", "txbxContent", "hdr", "ftr", "footnote", "endnote", "sdtContent"}
    MARKS = {"tab": "\t", "br": " ", "cr": " ", "noBreakHyphen": "-"}

    def __init__(self, xml: bytes) -> None:
        super().__init__(xml)
        self.found: list[Paragraph] = []
        self.inside: list[Paragraph] = []
        self.looks: list[bytes] = [b""]
        self.words: list[str] | None = None

    def begin(self, uri, name, attributes, start):
        main = uri in _WORD or uri in _DRAWING
        if main and name == "p":
            paragraph = Paragraph(start, name_of(self.open[-1][3]), alone=len(self.open) > 1 and self.open[-2][1] in self.KEEP_ONE)
            self.found.append(paragraph)
            self.inside.append(paragraph)
        elif main and name in ("r", "fld"):
            self.looks.append(b"")
        elif main and name == "t" and self.inside:
            self.words = []
        elif self.inside and name in self.MORE:
            for paragraph in self.inside:
                paragraph.holds_more = True

    def text(self, text):
        if self.words is not None:
            self.words.append(text)

    def finish(self, uri, name, start, end):
        if uri not in _WORD and uri not in _DRAWING:
            return
        parent = self.open[-1][1] if self.open else ""
        if name == "p" and self.inside:
            self.inside.pop().end = end
        elif name in ("r", "fld"):
            self.looks.pop()
        elif name == "rPr" and parent in ("r", "fld"):
            self.looks[-1] = self.xml[start:end]
        elif name == "pPr" and parent == "p" and self.inside:
            self.inside[-1].look = self.xml[start:end]
        elif name == "t" and self.words is not None:
            self.inside[-1].pieces.append(Piece(start, end, "".join(self.words), self.looks[-1]))
            self.words = None
        elif name in self.MARKS and self.inside and parent in ("r", "p"):
            self.inside[-1].pieces.append(Piece(start, end, self.MARKS[name], self.looks[-1], fixed=True))


def paragraphs(xml: bytes) -> list[Paragraph]:
    """Every paragraph of a part, in the order it begins."""
    walk = _Paragraphs(xml)
    walk.run()
    return walk.found
