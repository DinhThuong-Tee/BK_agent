"""Shared helpers for importing signed HUST PDFs into data/corpus_updates/.

Used by the 2026 student-affairs importers (qd10370-2026, hd-khung-ky-luat-2026,
hd-ren-luyen-2026). Every transformation here either keeps the PDF text
verbatim (whitespace aside) or is a documented, verified repair.
"""

import hashlib
import json
from pathlib import Path
import re
import unicodedata

import yaml

ROOT = Path(__file__).resolve().parents[2]

TONES = "̣̀́̃̉"          # huyền, sắc, ngã, hỏi, nặng
SHAPES = "̛̂̆"                       # mũ (â ê ô), trăng (ă), móc (ơ ư)
VOWELS = set("aeiouyAEIOUY")
VOWELS_LOWER = set("aeiouy")


def load_meta(source_id: str) -> tuple[dict, Path]:
    folder = ROOT / "data/corpus_sources" / source_id
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8-sig"))
    source = folder / "source.pdf"
    if not source.exists():  # Word forms keep the .docx, web-page sources keep the page itself
        source = folder / "source.docx" if (folder / "source.docx").exists() else folder / "source.html"
    if hashlib.sha256(source.read_bytes()).hexdigest() != meta["sha256"]:
        raise ValueError(f"{source_id}: {source.name} does not match meta.json sha256")
    return meta, source


def page_texts(pdf) -> list[str]:
    """Page texts with the printed page number (a lone 1–2 digit first line) removed."""
    texts = []
    for page in pdf.pages:
        lines = (page.extract_text() or "").splitlines()
        if lines and re.fullmatch(r"\s*\d{1,2}\s*", lines[0]):
            lines = lines[1:]
        texts.append("\n".join(lines))
    return texts


SYLLABLE = re.compile(r"[A-Za-zĐđ̀-ͯ]+")


def _fix_syllable(syllable: str) -> str:
    """Vietnamese rule: if a syllable has a shaped vowel (â ă ê ô ơ ư), its tone
    mark sits on that vowel (the last one for ươ). Move a misplaced tone there."""
    tones = [c for c in syllable if c in TONES]
    shapes = [i for i, c in enumerate(syllable) if c in SHAPES]
    if len(tones) != 1 or not shapes:
        return syllable
    stripped = syllable.replace(tones[0], "")
    last_shape = [i for i, c in enumerate(stripped) if c in SHAPES][-1]
    return stripped[:last_shape + 1] + tones[0] + stripped[last_shape + 1:]


def repair_vietnamese(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Reattach tone marks that the PDF text layer detached from their vowel.

    Some fonts emit the tone mark after the final consonant, after a space or
    after punctuation, e.g. "luyêṇ", "hôị", "đôṇ g", "bô ̣quản", "nghê,̣",
    "luyêṇ .". Steps (all on NFD text):
      1. a mark after punctuation is swapped before it ("nghê,̣" -> "nghệ,");
      2. a mark after a space is attached to the previous word ("bô ̣quản" -> "bộ quản");
      3. the stray space the font puts after a misplaced mark is dropped when it
         splits a syllable or precedes punctuation ("đôṇ g" -> "động", "luyêṇ ." -> "luyện.");
      4. within each syllable the tone is moved onto its shaped vowel ("hôị" -> "hội").
    Returns NFC text and (before, after) pairs for every changed syllable.
    """
    nfd = unicodedata.normalize("NFD", text)
    tone = f"[{TONES}]"
    nfd = re.sub(rf"([.,;:])({tone})", r"\2\1", nfd)
    nfd = re.sub(rf"(\S) ({tone}) ?", r"\1\2 ", nfd)
    nfd = re.sub(rf"(?<=[bcdghklmnpqrstvxđ])({tone}) (g(?![A-Za-z])|[.,;:])", r"\1\2", nfd)
    changes = []

    def fix(match):
        before = match.group(0)
        after = _fix_syllable(before)
        old, new = unicodedata.normalize("NFC", before), unicodedata.normalize("NFC", after)
        if old != new:
            changes.append((old, new))
        return after

    nfd = SYLLABLE.sub(fix, nfd)
    result = unicodedata.normalize("NFC", nfd)
    leftovers = re.findall(rf"\S{{0,4}}{tone}\S{{0,2}}", result)
    # A consonant carrying a tone mark (ṇ ṃ ṭ, but also ń ǹ ḿ ẁ, which NFC composes) never occurs in
    # Vietnamese: checked on NFD, where every such letter is a base letter followed by the mark.
    for match in re.finditer(r"([^\W\d_])([\u0300-\u036f]+)", unicodedata.normalize("NFD", result)):
        if match[1].lower() not in VOWELS_LOWER and any(mark in TONES for mark in match[2]):
            start = match.start()
            leftovers.append(unicodedata.normalize("NFC", match.string[max(0, start - 4):match.end() + 2]))
    if leftovers:
        raise ValueError(f"Detached tone marks remain: {leftovers[:10]}")
    return result, changes


def words(text: str) -> set[str]:
    return {w.lower() for w in re.findall(r"[^\W\d_]+", unicodedata.normalize("NFC", text))}


def verify_repairs(original: str, repaired: str, vocabulary: set[str]) -> list[str]:
    """Words that exist only after the repair must already be used elsewhere in the corpus.

    Returns the sorted list of such words (for verify.md)."""
    created = sorted(words(repaired) - words(original))
    unknown = [w for w in created if w not in vocabulary]
    if unknown:
        raise ValueError(f"Repaired words not found in corpus vocabulary: {unknown}")
    # Invariant: the repair only moves marks and drops spaces; the multiset of
    # non-space NFD code points is unchanged.
    if sorted(re.sub(r"\s", "", unicodedata.normalize("NFD", original))) != \
            sorted(re.sub(r"\s", "", unicodedata.normalize("NFD", repaired))):
        raise ValueError("Repair changed characters, not only their order/spacing")
    return created


def corpus_vocabulary(exclude_source: str | None = None, root: Path = ROOT) -> set[str]:
    """Words of the original archive and of the other sources' reviewed updates.

    Not input/: it already holds this source's repaired words, so a re-run would confirm its own repairs.
    The source being imported (exclude_source) is left out for the same reason."""
    words = set()
    paths = list((root / "data/input_archive/original_20261022").glob("*.md"))
    paths += [path for path in (root / "data/corpus_updates").rglob("*.md")
              if exclude_source is None or path.parent.name != exclude_source]
    for path in paths:
        words.update(w.lower() for w in re.findall(r"[^\W\d_]+", unicodedata.normalize("NFC", path.read_text(encoding="utf-8"))))
    return words


def md_table(headers: list[str], rows: list[list[str]]) -> str:
    assert all(len(row) == len(headers) for row in rows), "ragged table"
    def line(cells):
        return "| " + " | ".join(re.sub(r"\s+", " ", str(c)).replace("|", "/").strip() or "—" for c in cells) + " |"
    return "\n".join([line(headers), "|" + "---|" * len(headers)] + [line(r) for r in rows])


def write_update(source_id: str, topic: str, front: dict, sections: list[str],
                 folder: str = "data/corpus_updates") -> Path:
    """Write one source/topic update file. folder="data/corpus_review" keeps it out of input/."""
    out = ROOT / folder / source_id / f"{source_id}__{topic}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    body = "\n\n".join(s.strip() for s in sections) + "\n"
    out.write_text("---\n" + yaml.safe_dump({**front, "topic": topic}, allow_unicode=True, sort_keys=False)
                   + "---\n" + body, encoding="utf-8")
    return out


PROPER_NOUNS = ["Trần Đại Nghĩa", "Ngân hàng Chính sách xã hội", "Đại học Bách khoa Hà Nội", "ĐHBK Hà Nội",
                "Hà Nội", "Việt Nam", "NCS", "GDQP-AN", "GDQP&AN", "GDTC", "ECTS", "KSCS", "Elitech", "ELITECH"]


def sentence_case(text: str) -> str:
    """ALL-CAPS heading -> sentence case, keeping known proper nouns and acronyms."""
    result = " ".join(text.split()).lower()
    result = result[:1].upper() + result[1:]
    for noun in PROPER_NOUNS:
        result = re.sub(re.escape(noun.lower()), noun, result, flags=re.I)
    return result


def join_codes(text: str) -> str:
    """Re-join document codes split at a line break: "10662/QĐ- ĐHBK" -> "10662/QĐ-ĐHBK"."""
    return re.sub(r"(\d+/(?:\d{4}/)?[A-ZĐ]+(?:-[A-ZĐ]+)*)- (?=[A-ZĐ])", r"\1-", text)


def decision_sections(head: str, label: str, titles: dict, note: str = "") -> list[str]:
    """Sections for the "QUYẾT ĐỊNH:" articles of a decision page.

    `head` is the text before the attached regulation; `titles` maps article
    number -> short title. The preamble ("Căn cứ …") is appended to Điều 1.
    """
    from scripts.corpus_builder_v4 import normalize_pdf_lines
    lead = re.split(r"GIÁM ĐỐC ĐẠI HỌC BÁCH KHOA HÀ NỘI|HIỆU TRƯỞNG TRƯỜNG ĐẠI HỌC BÁCH KHOA HÀ NỘI",
                    head, maxsplit=1)[1].split("QUYẾT ĐỊNH:", 1)[0].strip()
    decision = head.split("QUYẾT ĐỊNH:", 1)[1].split("Nơi nhận:", 1)[0]
    parts = re.split(r"(?m)^Điều (\d)\. ", decision)
    assert [int(n) for n in parts[1::2]] == sorted(titles), parts[1::2]
    sections = []
    for number, body in zip(parts[1::2], parts[2::2]):
        body = join_codes(normalize_pdf_lines(body.strip()))
        if number == "1":
            body += f"\n\n**Căn cứ ban hành:** {join_codes(normalize_pdf_lines(lead))}"
            if note:
                body += f"\n\n{note}"
        sections.append(f"## Quyết định ban hành, Điều {number} — {label}: {titles[int(number)]}\n\n{body}")
    return sections


def article_sections(text: str, label: str, count: int, chapter_heading=r"Chương ([IVX]+)") -> list[tuple[int, str]]:
    """(number, section) for "Điều N. Title" articles 1..count, with "Thuộc Chương …" when chapters exist.

    Titles wrapped onto a lowercase continuation line are joined. Chapter headings
    ("Chương I" + uppercase title lines) are removed from article bodies.
    """
    from scripts.corpus_builder_v4 import normalize_pdf_lines
    chapter_re = rf"(?m)^{chapter_heading}\n((?:[A-ZĐÀ-Ỹ0-9 ,&\-–]+\n)+)"
    chapters = {m.start(): f"Chương {m[1]}: {sentence_case(m[2])}"
                for m in re.finditer(chapter_re, text)}
    # A lowercase line right after the title continues it, unless it is a point "a) …" of the article.
    heads = list(re.finditer(r"(?m)^Điều (\d+)\. ([^\n]+)(?:\n(?=[a-zđàáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ])(?![a-zđ]\) )([^\n]+))?", text))
    assert [int(m[1]) for m in heads] == list(range(1, count + 1)), [m[1] for m in heads]
    result = []
    for i, match in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        body = re.sub(chapter_re, "", text[match.end():end]).strip()
        title = (match[2].strip() + (" " + match[3].strip() if match[3] else "")).rstrip(".")
        inside = [name for pos, name in chapters.items() if pos < match.start()]
        prefix = f"Thuộc {inside[-1]}.\n\n" if inside else ""
        result.append((int(match[1]), f"## Điều {match[1]} — {label}: {title}\n\n{prefix}{join_codes(normalize_pdf_lines(body))}"))
    return result


def reviewed_pages(source_id: str) -> dict[int, str]:
    """Pages of the proofread OCR transcript data/corpus_updates/<id>/<id>.ocr.txt.

    The raw Tesseract output stays in data/corpus_sources/<id>/extracted.txt (never edited by hand).
    """
    path = ROOT / "data/corpus_updates" / source_id / f"{source_id}.ocr.txt"
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# OCR đã soát"), f"{path} is not a proofread OCR transcript"
    parts = re.split(r"(?m)^===== PDF page (\d+) =====\n", text)
    return {int(n): body.strip() for n, body in zip(parts[1::2], parts[2::2])}
