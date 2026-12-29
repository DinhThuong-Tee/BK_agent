"""The text of a Word or PowerPoint file, one line for each paragraph, and that text edited in the file.

The model gives ``old`` as it read it and ``new``; ``new`` takes the look of the words it replaces. The lines of both are
compared first, so a paragraph that is the same in both is not touched, one that is only in ``new`` is made like the one
before it, and in a paragraph that changed only the words that differ do."""
from __future__ import annotations

import difflib
import posixpath
import re
from collections import defaultdict
from dataclasses import dataclass
from xml.etree import ElementTree

from app.core.documents import ooxml
from app.core.documents.ooxml import Paragraph, Unreadable

HEADINGS = {"header": "[Đầu trang]", "footer": "[Chân trang]", "footnotes": "[Chú thích cuối trang]", "endnotes": "[Chú thích cuối tài liệu]"}
_SECTION_END = re.compile(rb"<(\w+:)?sectPr\b.*?(?:</(\w+:)?sectPr>|/>)", re.DOTALL)
WHOLE_LINES = "khi thêm, bớt hoặc gộp đoạn thì old phải gồm trọn các đoạn đó, từ đầu tới hết dòng"


@dataclass
class Line:
    text: str
    part: str = ""                      # of a heading this module wrote («[Slide 2]»): no part
    paragraph: Paragraph | None = None


def _relations(archive, name: str) -> dict[str, str]:
    """The parts another part names: {its id: the part}."""
    folder, file = posixpath.split(name)
    try:
        root = ElementTree.fromstring(ooxml.part(archive, f"{folder}/_rels/{file}.rels"))
    except (Unreadable, ElementTree.ParseError):
        return {}
    return {item.get("Id"): posixpath.normpath(posixpath.join(folder, item.get("Target", ""))).lstrip("/") if not item.get("Target", "").startswith("/")
            else item.get("Target")[1:] for item in root if item.get("TargetMode") != "External"}


def _slides(archive) -> list[str]:
    """The slides in the order they are shown."""
    names = set(archive.namelist())
    related = _relations(archive, "ppt/presentation.xml")
    shown = [related.get(found.decode()) for found in re.findall(rb"<(?:\w+:)?sldId\b[^>]*?\br:id=[\"']([^\"']+)", ooxml.part(archive, "ppt/presentation.xml"))]
    listed = [name for name in shown if name in names]
    return listed or sorted((name for name in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)), key=lambda name: int(re.search(r"\d+", name)[0]))


def _parts(archive, slides: bool) -> list[tuple[str, str]]:
    """(the heading shown before it, the part) in reading order."""
    if slides:
        return [(f"[Slide {number}]", name) for number, name in enumerate(_slides(archive), 1)]
    found = [("", "word/document.xml")]
    for kind, heading in HEADINGS.items():
        names = sorted(name for name in archive.namelist() if re.fullmatch(rf"word/{kind}\d*\.xml", name))
        found += [(heading, name) for name in names]
    return found


def _lines(archive, slides: bool) -> tuple[list[Line], dict[str, bytes]]:
    lines, sources = [], {}
    for heading, name in _parts(archive, slides):
        sources[name] = xml = ooxml.part(archive, name)
        found = [Line(paragraph.text, name, paragraph) for paragraph in ooxml.paragraphs(xml) if paragraph.text.strip()]
        if heading and (found or slides):
            lines.append(Line(heading))
        lines += found
    return lines, sources


def text(data: bytes, slides: bool) -> str:
    with ooxml.parts(data) as archive:
        return "\n".join(line.text for line in _lines(archive, slides)[0])


def finds(text: str, old: str) -> list[tuple[int, int]]:
    """Where ``old`` is in ``text``; a run of spaces, tabs or no-break spaces is one space."""
    pattern = r"\n".join(r"[ \t\xa0]*" + r"[ \t\xa0]+".join(map(re.escape, line.split())) + r"[ \t\xa0]*" if line.strip() else r"[ \t\xa0]*"
                         for line in old.strip().replace("\r\n", "\n").split("\n"))
    found = []
    for match in re.finditer(pattern, text):
        start, end = match.span()
        while start < end and text[start] in " \t\xa0":
            start += 1
        while end > start and text[end - 1] in " \t\xa0":
            end -= 1
        found.append((start, end))
    return found


def only(places: list, every: bool, number: int, reader: str = "") -> list:
    """The places ``old`` is in; Unreadable unless it is in one, or in some and all of them are to change."""
    if places and (every or len(places) == 1):
        return places
    why = "không có trong tệp" if not places else f"có ở {len(places)} chỗ; chép thêm chữ quanh nó, hoặc đặt every: true để sửa hết"
    raise Unreadable(f"Chỗ sửa {number}: đoạn old {why}.{reader or ' Đọc lại tệp và chép nguyên văn.'}")


def edited(data: bytes, slides: bool, edits: list[dict]) -> bytes:
    """The file with each edit {old, new, every} made, one after the other."""
    for number, edit in enumerate(edits, 1):
        with ooxml.parts(data) as archive:
            lines, sources = _lines(archive, slides)
        whole = "\n".join(line.text for line in lines)
        change = _Change()
        found = [place for place in finds(whole, edit["old"]) if lines[whole.count("\n", 0, place[0])].paragraph]  # not in a line the app wrote, as [Đầu trang]
        for start, end in only(found, bool(edit.get("every")), number):
            change.make(lines, whole, start, end, edit["new"].replace("\r\n", "\n").strip("\n"), number)
        data = ooxml.rewritten(data, change.parts(sources))
    return data


class _Change:
    """What one edit does, wherever its text is: words replaced in a paragraph, paragraphs taken out and put in."""

    def __init__(self) -> None:
        self.spans: dict[tuple[str, int], list[tuple[int, int, str]]] = defaultdict(list)
        self.gone: dict[tuple[str, int], bool] = {}
        self.new: dict[str, list[tuple[int, int, bytes]]] = defaultdict(list)
        self.known: dict[tuple[str, int], Paragraph] = {}

    def make(self, lines: list[Line], whole: str, start: int, end: int, new: str, number: int) -> None:
        first = whole.count("\n", 0, start)
        begin = start - (whole.rfind("\n", 0, start) + 1)
        touched = lines[first:first + whole.count("\n", start, end) + 1]
        if any(line.paragraph is None for line in touched) or len({line.part for line in touched}) > 1:
            raise Unreadable(f"Chỗ sửa {number}: old không được gồm dòng app ghi thêm như [Slide 2], và chỉ nằm trong một slide.")
        last_end = end - (whole.rfind("\n", 0, end) + 1)
        limits = [[0, len(line.text)] for line in touched]
        limits[0][0], limits[-1][1] = begin, last_end
        old_lines = [line.text[a:b] for line, (a, b) in zip(touched, limits)]
        new_lines = new.split("\n") if new else [""]
        cut_first, cut_last = begin > 0, last_end < len(touched[-1].text)
        for kind, a1, a2, b1, b2 in _aligned(old_lines, new_lines):
            if kind == "equal":
                continue
            pairs = min(a2 - a1, b2 - b1)
            if a2 - a1 != b2 - b1 and (cut_first and a1 == 0 and not pairs or cut_last and a2 == len(touched)):
                raise Unreadable(f"Chỗ sửa {number}: {WHOLE_LINES}.")
            for at in range(pairs):
                self._words(touched[a1 + at], *limits[a1 + at], new_lines[b1 + at])
            for line in touched[a1 + pairs:a2]:
                self._take_out(line)
            if b2 - b1 > pairs:
                model = touched[max(0, a1 + pairs - 1)]
                self._put_in(model, new_lines[b1 + pairs:b2], before=a1 + pairs == 0)

    def _words(self, line: Line, start: int, end: int, new: str) -> None:
        if not new and start == 0 and end == len(line.text):
            self._take_out(line)
            return
        key = (line.part, line.paragraph.start)
        self.known[key] = line.paragraph
        self.spans[key].append((start, end, new))

    def _take_out(self, line: Line) -> None:
        key, paragraph = (line.part, line.paragraph.start), line.paragraph
        self.known[key] = paragraph
        if paragraph.holds_more or paragraph.alone:
            self.spans[key].append((0, len(line.text), ""))
        else:
            self.gone[key] = True

    def _put_in(self, model: Line, texts: list[str], before: bool) -> None:
        paragraph = model.paragraph
        prefix = paragraph.tag.rpartition(b":")[0]
        name = (lambda local: prefix + b":" + local) if prefix else (lambda local: local)
        look = next((piece.look for piece in paragraph.pieces if piece.text.strip()), b"")
        made = b"".join(b"".join([b"<", paragraph.tag, b">", _SECTION_END.sub(b"", paragraph.look), b"<", name(b"r"), b">", look,
                                  _text_element(name(b"t"), text), b"</", name(b"r"), b"></", paragraph.tag, b">"]) for text in texts)
        at = paragraph.start if before else paragraph.end
        self.new[model.part].append((at, at, made))

    def parts(self, sources: dict[str, bytes]) -> dict[str, bytes]:
        changes: dict[str, list[tuple[int, int, bytes]]] = defaultdict(list)
        for (part, _), spans in self.spans.items():
            if (part, _) not in self.gone:
                changes[part] += _piece_changes(sources[part], self.known[part, _], spans)
        for part, start in self.gone:
            changes[part].append((start, self.known[part, start].end, b""))
        for part, new in self.new.items():
            changes[part] += new
        return {part: ooxml.spliced(sources[part], made) for part, made in changes.items()}


def _aligned(old: list[str], new: list[str]) -> list[tuple[str, int, int, int, int]]:
    """difflib's opcodes, an insertion or removal next to a changed line taken as one change with it."""
    if len(old) == len(new):
        return [("equal" if a == b else "replace", at, at + 1, at, at + 1) for at, (a, b) in enumerate(zip(old, new))]
    return difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()


def _text_element(name: bytes, text: str) -> bytes:
    """``w:t`` keeps the spaces at its ends only when it says so; a tab in Word is an element of its own."""
    if not name.startswith(b"a:") and "\t" in text:
        return (b"<" + name[:-1] + b"tab/>").join(_text_element(name, part) for part in text.split("\t"))
    keep = b"" if name.startswith(b"a:") else b' xml:space="preserve"'
    return b"<" + name + keep + b">" + ooxml.escaped(text) + b"</" + name + b">"


def _trimmed(old: str, new: str) -> tuple[int, int, str]:
    """Only what differs: (from, to, the new text) within ``old``."""
    start = 0
    while start < min(len(old), len(new)) and old[start] == new[start]:
        start += 1
    end = 0
    while end < min(len(old), len(new)) - start and old[-1 - end] == new[-1 - end]:
        end += 1
    return start, len(old) - end, new[start:len(new) - end]


def _piece_changes(xml: bytes, paragraph: Paragraph, spans: list[tuple[int, int, str]]) -> list[tuple[int, int, bytes]]:
    pieces, whole = paragraph.pieces, paragraph.text
    offsets, at = [], 0
    for piece in pieces:
        offsets.append(at)
        at += len(piece.text)
    texts = [piece.text for piece in pieces]
    for start, end, new in sorted(spans, reverse=True):
        first, last, words = _trimmed(whole[start:end], new)
        first, last = start + first, start + last
        if first == last and not words:
            continue
        # the piece that gets the new words: the one they replace, or the one they are written after
        asked = first if first < last else max(first - 1, 0)
        into = next(number for number, piece in enumerate(pieces) if offsets[number] <= asked < offsets[number] + len(piece.text))
        if pieces[into].fixed and words:
            near = [number for number in (*range(into - 1, -1, -1), *range(into + 1, len(pieces))) if not pieces[number].fixed]
            if not near:
                raise Unreadable("Đoạn này chỉ có dấu ngắt nên app không sửa được chữ trong đó.")
            into = near[0]
        spot = min(max(first - offsets[into], 0), len(pieces[into].text))
        for number, piece in enumerate(pieces):
            a, b = max(first, offsets[number]) - offsets[number], min(last, offsets[number] + len(piece.text)) - offsets[number]
            cut = texts[number]
            if a < b:
                cut = cut[:a] + cut[b:]
            if number == into:
                cut = cut[:spot] + words + cut[spot:]
            texts[number] = cut
    return [(piece.start, piece.end, b"" if piece.fixed else _text_element(ooxml.name_of(ooxml.tag_at(xml, piece.start)), text))
            for piece, text in zip(pieces, texts) if text != piece.text]
