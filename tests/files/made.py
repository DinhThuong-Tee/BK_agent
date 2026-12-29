"""Small Office and PDF files for the tests, written by hand: no program and no person's name is in them."""
from __future__ import annotations

import io
import zipfile

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
A = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
P = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def zipped(parts: dict[str, str | bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as file:
        for name, content in {"[Content_Types].xml": "<Types/>", **parts}.items():
            file.writestr(name, content)
    return out.getvalue()


def part(data: bytes, name: str) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as file:
        return file.read(name).decode("utf-8")


def _relations(targets: dict[str, tuple[str, str]]) -> str:
    rows = "".join(f'<Relationship Id="{key}" Type="{_REL}/{kind}" Target="{target}"/>' for key, (kind, target) in targets.items())
    return f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rows}</Relationships>'


def run(text: str, look: str = "") -> str:
    return f'<w:r>{f"<w:rPr>{look}</w:rPr>" if look else ""}<w:t xml:space="preserve">{text}</w:t></w:r>'


def paragraph(*runs: str, look: str = "") -> str:
    return f'<w:p>{f"<w:pPr>{look}</w:pPr>" if look else ""}{"".join(item if item.startswith("<") else run(item) for item in runs)}</w:p>'


def word(*blocks: str, header: str = "") -> bytes:
    """A .docx of ``blocks``: a text, or the XML of a paragraph or a table."""
    body = "".join(block if block.startswith("<") else paragraph(block) for block in blocks)
    parts = {"word/document.xml": f"<w:document {W}><w:body>{body}<w:sectPr/></w:body></w:document>", "word/media/anh.png": b"\x89PNG not touched"}
    targets = {}
    if header:
        parts["word/header1.xml"] = f"<w:hdr {W}>{paragraph(header)}</w:hdr>"
        targets["rId1"] = ("header", "header1.xml")
    return zipped({**parts, "word/_rels/document.xml.rels": _relations(targets)})


def slides(*pages: list[str]) -> bytes:
    """A .pptx with one text box a slide, one paragraph a line."""
    line = lambda text: f'<a:p><a:r><a:rPr b="1"/><a:t>{text}</a:t></a:r></a:p>'
    parts = {f"ppt/slides/slide{number}.xml": f"<p:sld {P} {A}><p:cSld><p:spTree><p:sp><p:txBody><a:bodyPr/>{''.join(map(line, page))}</p:txBody></p:sp>"
             f"</p:spTree></p:cSld></p:sld>" for number, page in enumerate(pages, 1)}
    listed = "".join(f'<p:sldId id="{255 + number}" r:id="rId{number}"/>' for number in range(1, len(pages) + 1))
    return zipped({"ppt/presentation.xml": f"<p:presentation {P} {R}><p:sldIdLst>{listed}</p:sldIdLst></p:presentation>",
                   "ppt/_rels/presentation.xml.rels": _relations({f"rId{n}": ("slide", f"slides/slide{n}.xml") for n in range(1, len(pages) + 1)}), **parts})


def sheet(rows: str, more: str = "", name: str = "Điểm") -> bytes:
    """An .xlsx with one sheet of the XML ``rows``. Style 1 is a date, style 2 a percent."""
    shared = ["Môn", "Điểm", "Giải tích", "20225098"]
    return zipped({
        "xl/workbook.xml": f'<workbook {S} {R}><sheets><sheet name="{name}" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": _relations({"rId1": ("worksheet", "worksheets/sheet1.xml"), "rId2": ("sharedStrings", "sharedStrings.xml"),
                                                  "rId3": ("styles", "styles.xml")}),
        "xl/sharedStrings.xml": f"<sst {S}>{''.join(f'<si><t>{text}</t></si>' for text in shared)}</sst>",
        "xl/styles.xml": f'<styleSheet {S}><cellXfs><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="9"/></cellXfs></styleSheet>',
        "xl/worksheets/sheet1.xml": f"<worksheet {S}><sheetData>{rows}</sheetData>{more}</worksheet>"})


def pdf(*pages: list[str]) -> bytes:
    """A PDF in Helvetica, one stretch of text a line; a tab begins a new column."""
    objects = [b"<</Type/Catalog/Pages 2 0 R>>", b"", b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>"]
    kids = []
    for page in pages:
        drawn = []
        for at, line in enumerate(page):
            for column, text in enumerate(line.split("\t")):
                safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                drawn.append(f"BT /F1 12 Tf {72 + 200 * column} {740 - 24 * at} Td ({safe}) Tj ET")
        content = "\n".join(drawn).encode("latin-1")
        objects.append(b"<</Length %d>>stream\n%s\nendstream" % (len(content), content))
        objects.append(b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Resources<</Font<</F1 3 0 R>>>>/Contents %d 0 R>>" % len(objects))
        kids.append(b"%d 0 R" % len(objects))
    objects[1] = b"<</Type/Pages/Count %d/Kids[%s]>>" % (len(kids), b" ".join(kids))
    out, places = b"%PDF-1.4\n", []
    for number, content in enumerate(objects, 1):
        places.append(len(out))
        out += b"%d 0 obj%s\nendobj\n" % (number, content)
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % place for place in places)
    return out + b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, start)
