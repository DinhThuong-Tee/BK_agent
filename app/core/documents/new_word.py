"""A new Word file from Markdown: headings, paragraphs, lists, tables, **bold** and *italic*. For what a student asks to be
written, and for a PDF whose words change too much to be changed in it."""
from __future__ import annotations

import io
import re
import zipfile

from app.core.documents.ooxml import escaped

_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_TYPES = (_HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          + "".join(f'<Override PartName="/word/{part}.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.{kind}+xml"/>'
                    for part, kind in (("document", "document.main"), ("styles", "styles"), ("numbering", "numbering"))) + "</Types>")
_OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_RELATIONS = _HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{}</Relationships>'
_SIZES = {1: 32, 2: 28, 3: 26}
_STYLES = (_HEAD + f'<w:styles {_W}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" '
           'w:cs="Times New Roman" w:eastAsia="Times New Roman"/><w:sz w:val="26"/><w:szCs w:val="26"/><w:lang w:val="vi-VN"/></w:rPr></w:rPrDefault>'
           '<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="312" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
           '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
           + "".join(f'<w:style w:type="paragraph" w:styleId="Heading{level}"><w:name w:val="heading {level}"/><w:basedOn w:val="Normal"/>'
                     f'<w:next w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="240"/><w:outlineLvl w:val="{level - 1}"/></w:pPr>'
                     f'<w:rPr><w:b/><w:sz w:val="{size}"/><w:szCs w:val="{size}"/></w:rPr></w:style>' for level, size in _SIZES.items())
           + "</w:styles>")
_PAGE = ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1701" '
         'w:header="709" w:footer="709" w:gutter="0"/></w:sectPr>')
_BORDERS = "<w:tblBorders>" + "".join(f'<w:{side} w:val="single" w:sz="4" w:space="0" w:color="auto"/>' for side in
                                      ("top", "left", "bottom", "right", "insideH", "insideV")) + "</w:tblBorders>"
_INLINE = re.compile(r"\*\*(.+?)\*\*|(?<![\w*])\*([^*\s](?:[^*]*[^*\s])?)\*(?![\w*])")
_ROW = re.compile(r"\s*\|.*\|\s*\Z")


def _run(text: str, look: str = "") -> str:
    return f'<w:r>{f"<w:rPr>{look}</w:rPr>" if look else ""}<w:t xml:space="preserve">{escaped(text).decode()}</w:t></w:r>' if text else ""


def _runs(text: str) -> str:
    out, at = [], 0
    for found in _INLINE.finditer(text):
        out += [_run(text[at:found.start()]), _run(found[1], "<w:b/>") if found[1] else _run(found[2], "<w:i/>")]
        at = found.end()
    return "".join([*out, _run(text[at:])])


def _paragraph(text: str, look: str = "") -> str:
    return f'<w:p>{f"<w:pPr>{look}</w:pPr>" if look else ""}{_runs(text)}</w:p>'


def _table(rows: list[str]) -> str:
    cells = [[cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", row.strip()[1:-1])] for row in rows]
    cells = [row for row in cells if not all(re.fullmatch(r":?-+:?", cell) for cell in row)]
    if not cells:
        return ""
    width = max(map(len, cells))
    size = 9071 // width
    body = "".join("<w:tr>" + "".join(f'<w:tc><w:tcPr><w:tcW w:w="{size}" w:type="dxa"/></w:tcPr>'
                                      + _paragraph(f"**{cell}**" if number == 0 and cell and "**" not in cell else cell) + "</w:tc>"
                                      for cell in [*row, *[""] * (width - len(row))]) + "</w:tr>" for number, row in enumerate(cells))
    return (f'<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/>{_BORDERS}</w:tblPr><w:tblGrid>{f"""<w:gridCol w:w="{size}"/>""" * width}</w:tblGrid>'
            f"{body}</w:tbl><w:p/>")


def made(markdown: str) -> bytes:
    """The Word file. A list keeps going until another kind of line; each numbered list begins at 1."""
    body, table, numbered, lists = [], [], False, 1
    for line in [*markdown.replace("\r\n", "\n").split("\n"), ""]:
        if _ROW.match(line):
            table.append(line)
            continue
        if table:
            body.append(_table(table))
            table, numbered = [], False
        heading = re.match(r"(#{1,6})\s+(.+)", line)
        bullet = re.match(r"(\s*)[-*+]\s+(.+)", line)
        number = re.match(r"(\s*)\d+[.)]\s+(.+)", line)
        if heading:
            body.append(_paragraph(heading[2].replace("**", ""), f'<w:pStyle w:val="Heading{min(len(heading[1]), 3)}"/>'))
        elif bullet or number:
            found = bullet or number
            if number and not numbered:
                lists += 1
            level = min(len(found[1].expandtabs(4)) // 2, 2)
            body.append(_paragraph(found[2], f'<w:numPr><w:ilvl w:val="{level}"/><w:numId w:val="{1 if bullet else lists}"/></w:numPr>'))
        elif line.strip():
            body.append(_paragraph(line.strip()))
        if line.strip() and not (bullet and bullet[1]):  # a list inside a numbered one does not end it
            numbered = bool(number)
    levels = lambda kind: "".join(
        f'<w:lvl w:ilvl="{level}"><w:start w:val="1"/><w:numFmt w:val="{"bullet" if kind == "bullet" else "decimal"}"/>'
        f'<w:lvlText w:val="{"•" if kind == "bullet" else f"%{level + 1}."}"/><w:lvlJc w:val="left"/>'
        f'<w:pPr><w:ind w:left="{720 + 360 * level}" w:hanging="360"/></w:pPr></w:lvl>' for level in range(3))
    numbering = (_HEAD + f'<w:numbering {_W}><w:abstractNum w:abstractNumId="0">{levels("bullet")}</w:abstractNum>'
                 f'<w:abstractNum w:abstractNumId="1">{levels("decimal")}</w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'
                 + "".join(f'<w:num w:numId="{number}"><w:abstractNumId w:val="1"/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride></w:num>'
                           for number in range(2, lists + 1)) + "</w:numbering>")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as file:
        file.writestr("[Content_Types].xml", _TYPES)
        file.writestr("_rels/.rels", _RELATIONS.format(f'<Relationship Id="rId1" Type="{_OFFICE}/officeDocument" Target="word/document.xml"/>'))
        file.writestr("word/_rels/document.xml.rels", _RELATIONS.format("".join(
            f'<Relationship Id="rId{number}" Type="{_OFFICE}/{part}" Target="{part}.xml"/>' for number, part in enumerate(("styles", "numbering"), 1))))
        file.writestr("word/document.xml", _HEAD + f"<w:document {_W}><w:body>{''.join(body) or '<w:p/>'}{_PAGE}</w:body></w:document>")
        file.writestr("word/styles.xml", _STYLES)
        file.writestr("word/numbering.xml", numbering)
    return out.getvalue()
