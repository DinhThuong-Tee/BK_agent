"""A PDF's text, its pages as pictures, and words changed in it.

A PDF keeps each stretch of text at its own place, in a font that often holds only the letters it needed. So the stretches
that hold the old words are taken out and written again at the same place in a like font of Windows, and the rest of that
line is moved along. That works within one line. What does not fit, a scan, or text inside a drawing is refused: the student
then gets a new Word file instead of a page that looks right and is not. The rest of the page is compared before and after,
as a picture (``_same_elsewhere``).

pdfium is not made for threads: every call is made under ``LOCK``."""
from __future__ import annotations

import ctypes
import io
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path

import pypdfium2
import pypdfium2.raw as raw

from app.core.documents.ooxml import Unreadable
from app.core.documents.word_slides import only

LOCK = threading.RLock()
MAX_PAGES = 300
SCANNED = "PDF này là bản quét (ảnh chụp trang giấy), không có chữ để đọc hay sửa. Sinh viên gửi ảnh chụp trang vào chat thì app đọc được chữ."
TOO_LONG = ("chữ mới dài quá chỗ trống của dòng đó trong PDF. PDF không tự xuống dòng được: dùng chữ ngắn hơn, hoặc làm một "
            "tệp Word mới bằng content")
_READ_AS = str.maketrans({"\ufffe": "-", "\x02": "-", "\xa0": " "})  # pdfium's mark for a hyphen at a line end; a font whose space is a no-break one
_SMALLEST = 0.8  # how far new words may shrink to fit
_FONTS = {"serif": ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"), "sans": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
          "calibri": ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"), "mono": ("cour.ttf", "courbd.ttf", "couri.ttf", "courbi.ttf")}


def _open(data: bytes) -> pypdfium2.PdfDocument:
    try:
        return pypdfium2.PdfDocument(data)
    except pypdfium2.PdfiumError as failure:
        locked = "password" in str(failure).lower()
        raise Unreadable("PDF có mật khẩu nên app không mở được." if locked else "Không đọc được PDF này; tệp có thể bị hỏng.") from None


def pages(data: bytes) -> int:
    with LOCK, _open(data) as found:
        return len(found)


def text(data: bytes, seconds: float | None = None) -> str:
    """Each page's lines under «[Trang n]». ``seconds``: stop there (a search)."""
    import time

    began, lines, any_text = time.monotonic(), [], False
    with LOCK, _open(data) as found:
        for number in range(min(len(found), MAX_PAGES)):
            page = found[number]
            words = page.get_textpage()
            here = [line.rstrip() for line in re.split(r"\r\n|\r|\n", words.get_text_range()) if line.strip()]
            words.close()
            page.close()
            any_text = any_text or bool(here)
            lines += [f"[Trang {number + 1}]", *(line.translate(_READ_AS) for line in here)]
            if seconds is not None and time.monotonic() - began > seconds:
                break
        if len(found) > MAX_PAGES:
            lines.append(f"[Chỉ đọc {MAX_PAGES}/{len(found)} trang đầu.]")
    if not any_text:
        raise Unreadable(SCANNED)
    return "\n".join(lines)


def picture(data: bytes, number: int, width: int) -> bytes:
    """One page as a PNG of this many pixels across. IndexError when there is no such page."""
    with LOCK, _open(data) as found:
        if not 0 <= number < len(found):
            raise IndexError(number)
        page = found[number]
        scale = min(width / max(page.get_width(), 1), 4000 / max(page.get_height(), 1))
        image = page.render(scale=scale).to_pil()
    out = io.BytesIO()
    image.convert("RGB").save(out, "PNG")
    return out.getvalue()


@dataclass
class _Letter:
    at: int
    text: str
    left: float
    right: float
    bottom: float
    top: float
    object: int  # the address of the text object that draws it


def _letters(page, words) -> list[list[_Letter]]:
    """The letters of each line of the page, by pdfium's own order."""
    lines: list[list[_Letter]] = [[]]
    box = [ctypes.c_double() for _ in range(4)]
    for at in range(raw.FPDFText_CountChars(words)):
        letter = chr(raw.FPDFText_GetUnicode(words, at) or 0xFFFD)
        if letter in "\r\n":
            if lines[-1]:
                lines.append([])
            continue
        raw.FPDFText_GetCharBox(words, at, *box)  # left, right, bottom, top
        owner = raw.FPDFText_GetTextObject(words, at)
        address = ctypes.cast(owner, ctypes.c_void_p).value or 0 if owner else 0
        lines[-1].append(_Letter(at, letter, *(edge.value for edge in box), address))
    return [line for line in lines if line]


def _finds(line: list[_Letter], old: str) -> list[tuple[int, int]]:
    pattern = r"[ \t]*".join(map(re.escape, "".join(old.split())))
    return [found.span() for found in re.finditer(pattern, "".join(letter.text for letter in line).translate(_READ_AS))]


def edited(data: bytes, edits: list[dict]) -> bytes:
    """The PDF with each edit {old, new, every} made."""
    with LOCK:
        for number, edit in enumerate(edits, 1):
            data = _one(data, edit["old"], edit["new"].strip(), bool(edit.get("every")), number)
    return data


def _one(data: bytes, old: str, new: str, every: bool, number: int) -> bytes:
    if "\n" in old.strip() or "\n" in new:
        raise Unreadable(f"Chỗ sửa {number}: trong PDF mỗi chỗ sửa chỉ nằm trong một dòng; chia theo từng dòng, hoặc làm tệp Word mới bằng content.")
    with _open(data) as found:
        places = []
        for at in range(min(len(found), MAX_PAGES)):
            page = found[at]
            words = page.get_textpage()
            for line in _letters(page, words):
                places += [(at, line[start:end][0].at, line[start:end][-1].at) for start, end in _finds(line, old)]
            words.close()
            page.close()
        fonts: dict[str, object] = {}
        # From the last to the first: what was changed is behind what is still to be found.
        for at, first, last in sorted(only(places, every, number), reverse=True):
            before = found[at].render(scale=1).to_pil().convert("L")
            page = found[at]
            area = _write(found, page, first, last, new, fonts, number)
            if not raw.FPDFPage_GenerateContent(page):
                raise Unreadable(f"Chỗ sửa {number}: không ghi lại được trang {at + 1} của PDF này.")
            page.close()
            _same_elsewhere(before, found[at], area, at + 1, number)
        out = io.BytesIO()
        found.save(out)
    return out.getvalue()


def _write(document, page, first: int, last: int, new: str, fonts: dict, number: int) -> tuple[float, float, float, float]:
    """Change the letters first..last of the page; returns the area that changed, in points."""
    words = page.get_textpage()
    line = next(line for line in _letters(page, words) if line[0].at <= first <= line[-1].at)
    height = max(letter.top - letter.bottom for letter in line) or 10
    begin = next(at for at, letter in enumerate(line) if letter.at == first)
    end = next(at for at, letter in enumerate(line) if letter.at == last)
    # The stretch of the line these words belong to: a wide gap is the next column of a table.
    stop = end
    while stop + 1 < len(line) and _gap(line, stop) < 1.6 * height:
        stop += 1
    group = [letter for letter in line[:stop + 1] if letter.object]
    owners = list(dict.fromkeys(letter.object for letter in line[begin:end + 1] if letter.object))
    if not owners:
        raise Unreadable(f"Chỗ sửa {number}: chữ này không sửa được trong PDF.")
    every_letter = [letter for one in _letters(page, words) for letter in one if letter.object in owners]
    inside = {letter.at for letter in line}
    if any(letter.at not in inside for letter in every_letter):
        raise Unreadable(f"Chỗ sửa {number}: PDF này ghi nhiều dòng liền một khối nên app không sửa riêng được; hãy làm tệp Word mới bằng content.")
    objects = {ctypes.cast(owner.raw, ctypes.c_void_p).value: owner for owner in page.get_objects(filter=[raw.FPDF_PAGEOBJ_TEXT], max_depth=1)}
    if any(owner not in objects for owner in owners):
        raise Unreadable(f"Chỗ sửa {number}: chữ này nằm trong hình hoặc mẫu của PDF nên app không sửa được.")
    indexes = [at for at, letter in enumerate(line) if letter.object in owners]
    whole = "".join(line[at].text for at in range(indexes[0], begin)) + new + "".join(line[at].text for at in range(end + 1, indexes[-1] + 1))
    model = objects[line[begin].object if line[begin].object in objects else owners[0]].raw
    old_left, old_right = min(line[at].left for at in indexes), max(line[at].right for at in indexes)
    # Which font and weight come from the letters at the start of the words.
    matrix = raw.FS_MATRIX()
    raw.FPDFPageObj_GetMatrix(model, matrix)
    if abs(matrix.b) > 0.01 * abs(matrix.a or 1) or abs(matrix.c) > 0.4 * abs(matrix.d or 1) or matrix.a <= 0:
        raise Unreadable(f"Chỗ sửa {number}: chữ này nằm nghiêng hoặc xoay trong PDF nên app không sửa được.")
    size = ctypes.c_float()
    raw.FPDFTextObj_GetFontSize(model, size)
    followers = [objects[owner] for owner in dict.fromkeys(letter.object for letter in line[indexes[-1] + 1:stop + 1])
                 if owner in objects and owner not in owners]
    follow_right = max((letter.right for letter in line[indexes[-1] + 1:stop + 1]), default=old_right)
    beyond = [letter.left for letter in line[stop + 1:] if letter.object]
    limit = min(beyond) - 0.5 * height if beyond else max(_right_edge(page, words), follow_right)
    area_right = follow_right
    made = None
    if whole.strip():
        font = _font(document, model, fonts, whole, number)
        made = raw.FPDFPageObj_CreateTextObj(document, font, size.value)
        encoded = whole.rstrip().encode("utf-16-le") + b"\0\0"
        buffer = ctypes.create_string_buffer(encoded)
        raw.FPDFText_SetText(made, ctypes.cast(buffer, raw.FPDF_WIDESTRING))
        color = [ctypes.c_uint() for _ in range(4)]
        if raw.FPDFPageObj_GetFillColor(model, *color):
            raw.FPDFPageObj_SetFillColor(made, *(part.value for part in color))
        first_matrix = raw.FS_MATRIX()
        raw.FPDFPageObj_GetMatrix(objects[owners[0]].raw, first_matrix)
        raw.FPDFPageObj_SetMatrix(made, raw.FS_MATRIX(matrix.a, 0, matrix.c, matrix.d, first_matrix.e, first_matrix.f))
        left, right = _bounds(made)
        width, room = right - left, limit - (follow_right - old_right) - old_left
        if width > room:
            if width * _SMALLEST > room:
                raw.FPDFPageObj_Destroy(made)
                raise Unreadable(f"Chỗ sửa {number}: {TOO_LONG}.")
            raw.FPDFPageObj_SetMatrix(made, raw.FS_MATRIX(matrix.a * room / width, 0, matrix.c, matrix.d, first_matrix.e, first_matrix.f))
        new_right = _bounds(made)[1]
    else:
        new_right = old_left
    addresses = [ctypes.cast(raw.FPDFPage_GetObject(page, at), ctypes.c_void_p).value for at in range(raw.FPDFPage_CountObjects(page))]
    place = min(addresses.index(owner) for owner in owners)
    for owner in owners:
        if not raw.FPDFPage_RemoveObject(page, objects[owner].raw):
            raise Unreadable(f"Chỗ sửa {number}: chữ này không sửa được trong PDF.")
        raw.FPDFPageObj_Destroy(objects[owner].raw)
    if made is not None:
        raw.FPDFPage_InsertObjectAtIndex(page, made, place)
    shift = new_right - old_right
    if whole.strip() and abs(shift) < 0.02 * height:
        shift = 0.0
    for follower in followers:
        raw.FPDFPageObj_Transform(follower.raw, 1, 0, 0, 1, shift, 0)
    words.close()
    bottom, top = min(letter.bottom for letter in group), max(letter.top for letter in group)
    return old_left - 2, bottom - 0.5 * height, max(area_right, follow_right + shift, new_right) + 3, top + 0.5 * height


def _gap(line: list[_Letter], at: int) -> float:
    """The room between a letter and the next one drawn; the spaces between them count as room."""
    if not line[at].text.strip():
        return 0.0
    after = next((letter for letter in line[at + 1:] if letter.text.strip()), None)
    return after.left - line[at].right if after else 0.0


def _bounds(owner) -> tuple[float, float]:
    left, bottom, right, top = (ctypes.c_float() for _ in range(4))
    raw.FPDFPageObj_GetBounds(owner, left, bottom, right, top)
    return left.value, right.value


def _right_edge(page, words) -> float:
    """How far to the right the page's text goes: a line may be made as long as the longest one."""
    letters = [letter.right for line in _letters(page, words) for letter in line if letter.text.strip()]
    return min(max(letters), page.get_width() - 10)


def _font(document, model, fonts: dict, text: str, number: int):
    """A font of Windows like the one of ``model``, whole in the file. Unreadable when it lacks a letter."""
    found = raw.FPDFTextObj_GetFont(model)
    size = raw.FPDFFont_GetBaseFontName(found, None, 0)
    buffer = ctypes.create_string_buffer(max(int(size), 1))
    raw.FPDFFont_GetBaseFontName(found, buffer, size)
    name = buffer.value.decode("utf-8", "replace").lower()
    flags, angle = raw.FPDFFont_GetFlags(found), ctypes.c_int()
    raw.FPDFFont_GetItalicAngle(found, angle)
    bold = "bold" in name or "black" in name or re.search(r"(?:^|[-,+])\w*(?:bx|bd)\d*", name) is not None or flags & 0x40000
    italic = "italic" in name or "oblique" in name or flags & 0x40
    family = ("calibri" if "calibri" in name or "carlito" in name else "mono" if flags & 1 or "cour" in name or "mono" in name
              else "sans" if re.search(r"arial|helvet|sans|verdana|tahoma|segoe|roboto|lato", name) or not flags & 2 and "times" not in name and "cm" not in name
              else "serif")
    file = Path(os.environ.get("SystemRoot", "C:\\Windows")) / "Fonts" / _FONTS[family][(1 if bold else 0) + (2 if italic else 0)]
    if not file.is_file():
        file = file.with_name("arial.ttf")
    if str(file) not in fonts:
        try:
            data = file.read_bytes()
        except OSError:
            raise Unreadable("Máy này thiếu phông chữ để ghi vào PDF; hãy làm tệp Word mới bằng content.") from None
        array = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        loaded = raw.FPDFText_LoadFont(document, array, len(data), raw.FPDF_FONT_TRUETYPE, True)
        if not loaded:
            raise Unreadable("Không nạp được phông chữ để ghi vào PDF.")
        fonts[str(file)] = (loaded, _known_letters(data), array)
    loaded, known, _ = fonts[str(file)]
    missing = [letter for letter in text if letter.strip() and known and ord(letter) not in known]
    if missing:
        raise Unreadable(f"Chỗ sửa {number}: dòng này có ký hiệu «{missing[0]}» mà app không ghi được vào PDF; hãy làm tệp Word mới bằng content.")
    return loaded


def _known_letters(font: bytes) -> set[int]:
    """The code points a TrueType font has, from its ``cmap`` table (format 4: all of Vietnamese is there)."""
    def number(at: int, size: int = 2) -> int:
        return int.from_bytes(font[at:at + size], "big")

    tables = {font[12 + 16 * i:16 + 16 * i]: number(12 + 16 * i + 8, 4) for i in range(number(4))}
    base = tables.get(b"cmap")
    if base is None:
        return set()
    for i in range(number(base + 2)):
        start = base + number(base + 4 + 8 * i + 4, 4)
        if number(start) != 4:
            continue
        count = number(start + 6) // 2
        ends, starts = start + 14, start + 16 + 2 * count
        return {code for segment in range(count) for code in range(number(starts + 2 * segment), number(ends + 2 * segment) + 1) if code != 0xFFFF}
    return set()


def _same_elsewhere(before, page, area: tuple[float, float, float, float], shown: int, number: int) -> None:
    """Writing a page again can lose part of an unusual one: refuse unless all outside the changed area looks the same."""
    from PIL import ImageChops, ImageDraw

    after = page.render(scale=1).to_pil().convert("L")
    if after.size != before.size:
        raise Unreadable(f"Chỗ sửa {number}: không ghi lại được trang {shown} của PDF này.")
    difference = ImageChops.difference(before, after).point(lambda value: 255 if value > 60 else 0)
    height = page.get_height()
    left, bottom, right, top = area
    ImageDraw.Draw(difference).rectangle((max(left, 0), max(height - top, 0), max(right, left, 1), max(height - bottom, 1)), fill=0)
    changed = difference.histogram()[255]
    if changed > 30:
        raise Unreadable(f"Chỗ sửa {number}: PDF này có cấu trúc lạ nên sửa vào sẽ hỏng phần khác của trang {shown}; hãy làm tệp Word mới bằng content.")
