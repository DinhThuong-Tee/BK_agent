"""Import QĐ 119/QĐ-ĐHBK-ĐT (15/01/2021): quy định ngoại ngữ áp dụng từ K65 — Quyết định, Điều 1–7, Phụ lục 1–9.

Scanned PDF (22 pages) on ctt.hust.edu.vn (bài viết 38018; CTSV handbook "Áp dụng từ khóa K65").
The PDF's own text layer is a broken legacy OCR. Pages 1–4 come from a proofread Tesseract
transcript; Phụ lục 1–9 (pages 5–22, scanned tables) were transcribed by hand from the page
images into the same transcript (each page marked "[đã chép tay từ ảnh trang N]").
The appendices are indexed (decision 13, option b, 2026-11-26): the retriever leaves past-cohort ("khóa cũ")
passages out unless the question names K65–K67, so the K65 tables no longer push current-cohort answers out.
--review writes them to data/corpus_review instead (the earlier option c).
The K68 regulation (hd-ngoaingu-k68-2024, Điều 7) applies from khóa 68; this one covers
K65–K67 (Điều 7) until those cohorts finish.
"""

from pathlib import Path
import re
import sys

import tiktoken

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._vn_pdf import article_sections, decision_sections, load_meta, reviewed_pages, write_update

SID = "qd119-2021"
LABEL = "Quy định ngoại ngữ từ K65 (QĐ 119/2021)"
CAPTION = re.compile(r"^(?:Bảng (\d\.\d)\.? |(\d)\. Bảng )(.+)$")
BUDGET = 300  # o200k tokens per appendix section body; longer tables are cut into parts that repeat the header
ENCODE = tiktoken.get_encoding("o200k_base").encode


def appendix_lines(pages):
    """(page, line) pairs for pages 5–22 without the transcription markers."""
    out = []
    for number in range(5, 23):
        lines = pages[number].splitlines()
        assert lines[0] == f"[đã chép tay từ ảnh trang {number}]", (number, lines[0])
        out += [(number, line) for line in lines[1:] if line.strip()]
    return out


def split_appendices(lines):
    appendices, current = [], None
    i = 0
    while i < len(lines):
        page, line = lines[i]
        m = re.fullmatch(r"PHỤ LỤC (\d)", line)
        if m:
            current = {"number": m[1], "title": lines[i + 1][1], "lines": []}
            appendices.append(current)
            i += 2
            continue
        current["lines"].append((page, line))
        i += 1
    assert [a["number"] for a in appendices] == [str(n) for n in range(1, 10)]
    return appendices


def units(appendix):
    """Cut an appendix at each table caption ("Bảng 3.1 …", "1. Bảng …")."""
    out, current = [], {"caption": None, "lines": []}
    for page, line in appendix["lines"]:
        if CAPTION.match(line) and current["lines"]:
            out.append(current)
            current = {"caption": None, "lines": []}
        if CAPTION.match(line) and current["caption"] is None:
            current["caption"] = line
            current["lines"].append((page, line))  # caption kept as the unit's first line
            continue
        current["lines"].append((page, line))
    out.append(current)
    return out


def render_body(lines):
    """Lines -> Markdown with a blank line around each table. Returns a list of table-aware chunks."""
    blocks, table = [], None
    for _, line in lines:
        if line.startswith("|"):
            if table is None:
                table = []
                blocks.append(("table", table))
            table.append(line)
        else:
            table = None
            blocks.append(("text", line))
    return blocks


def render(blocks, part, first):
    """Text before the table only in the first part; notes/legend after the table in every part."""
    text, done = [], False
    for kind, value in blocks:
        if kind == "table":
            text.append("\n" + "\n".join(value[:2] + part) + "\n")  # blank line around the table
            done = True
        elif first or done:
            text.append(value)
    return "\n".join(text)


def pack(blocks, rows):
    """Greedy row groups whose rendered body stays within BUDGET tokens."""
    if not rows:
        return [[]]
    parts, current = [], []
    for row in rows:
        candidate = current + [row]
        if current and len(ENCODE(render(blocks, candidate, not parts))) > BUDGET:
            parts.append(current)
            current = [row]
        else:
            current = candidate
    parts.append(current)
    return parts


APPENDIX_PROGRAMS = {"3": "CTĐT chuẩn", "4": "CTĐT tài năng", "5": "tiên tiến (tiếng Anh)",
                     "6": "hợp tác quốc tế IEP (tiếng Anh)", "7": "PFIEV, tiên tiến tiếng Pháp",
                     "8": "CTĐT tiếng Đức", "9": "CTĐT tiếng Nhật"}
APPENDIX_SHORT = {"3": "chương trình chuẩn", "4": "tài năng", "5": "tiên tiến", "6": "hợp tác quốc tế", "7": "PFIEV",
                  "8": "tiếng Đức", "9": "tiếng Nhật"}


def sections_for(appendix):
    number, title = appendix["number"], appendix["title"]
    out = []
    for unit in units(appendix):
        pages = sorted({p for p, _ in unit["lines"]})
        m = CAPTION.match(unit["caption"] or "")
        if m:
            label = f"Bảng {m[1]}" if m[1] else f"Bảng {m[2]}"
            name = m[3].strip() if m[1] else "Bảng " + m[3].strip()  # "1. Bảng quy đổi …" keeps its own word
        else:
            label, name = "", title
        blocks = render_body(unit["lines"][1:] if m else unit["lines"])
        tables = [b for b in blocks if b[0] == "table"]
        assert len(tables) <= 1, (number, label)
        rows = tables[0][1][2:] if tables else []
        parts = pack(blocks, rows)
        pages_note = f"Nguồn bảng: trang PDF {', '.join(map(str, pages))} [đã chép tay từ ảnh trang {', '.join(map(str, pages))}]."
        for k, part in enumerate(parts, 1):
            body = render(blocks, part, k == 1)
            suffix = f" (phần {k}/{len(parts)})" if len(parts) > 1 else ""
            short = APPENDIX_SHORT.get(str(number))
            shown = f"{name} ({short})" if short and short.lower() not in name.lower() else name
            head = f"## Phụ lục {number}{(' ' + label) if label else ''}{suffix} — {LABEL}: {shown}"
            # Each table's own programmes in its scope line, as for the K68 rules (T-QA-10b).
            scope = (f"<!-- applies_to: programs={APPENDIX_PROGRAMS[str(number)]} -->\n\n"
                     if str(number) in APPENDIX_PROGRAMS else "")
            out.append(f"{head}\n\n{scope}Thuộc Phụ lục {number}: {title}.\n\n{body.strip()}\n\n{pages_note}")
    return out


def main():
    meta, _ = load_meta(SID)
    pages = reviewed_pages(SID)
    assert sorted(pages) == list(range(1, 23))
    articles = decision_sections(pages[1], LABEL, {1: "Ban hành Quy định", 2: "Giao nhiệm vụ thực hiện",
                                                   3: "Hiệu lực và trách nhiệm thi hành"})
    regulation = "\n".join(pages[i] for i in (2, 3, 4)).split("Bách khoa Hà Nội)\n", 1)[1]
    articles += [s for _, s in article_sections(regulation, LABEL, 7)]
    appendices = []
    for appendix in split_appendices(appendix_lines(pages)):
        appendices += sections_for(appendix)
    for needle in ("tối đa 14 TC và tối thiểu 8 TC", "ít nhất 90 tiết", "tối thiểu 80%"):
        assert needle in "\n".join(articles), needle
    for needle in ("| Điều kiện khi xét tốt nghiệp | 500 |", "| Điều kiện khi xét tốt nghiệp | 600 |",
                   "IELTS 5.5 quốc tế hoặc TOEFL iBT 61", "| C1 | TDN5 | DSD2 | C1 |", "| N3 | B2 |",
                   "| 18 | FL1127 | IELTS Writing 2 |", "[đã chép tay từ ảnh trang 22]"):
        assert needle in "\n".join(appendices), needle
    front = {
        "source_id": SID,
        "title": "Quy định ngoại ngữ từ K65",
        "doc_type": "quy_dinh",
        "decision_number": "119/QĐ-ĐHBK-ĐT",
        "issued_on": "2021-01-15",
        "effective_from": "năm học 2020-2021 (Điều 7)",
        "supersedes": [],
        "validity": "khoa_cu",
        "applies_to": {"level": ["dai_hoc"], "cohorts": "K65–K67 (từ K68 áp dụng quy định 2024)",
                       "programs": "theo Điều 1"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "ocr_da_soat",
        "scope": "Quyết định Điều 1–3, Quy định Điều 1–7 (trang 1–4); Phụ lục 1–9 (trang 5–22, 25 bảng chép tay từ ảnh).",
    }
    write_update(SID, "09_ngoai_ngu", front, articles)
    # Appendices: verified hand transcription. Indexed by default (decision 13, option b); --review keeps them out.
    review = {**front, "verification": "bang_tu_anh",
              "scope": "Phụ lục 1–9 (trang 5–22, 25 bảng chép tay từ ảnh)."}
    folder = "data/corpus_review" if "--review" in sys.argv else "data/corpus_updates"
    if folder == "data/corpus_updates":
        write_update(SID, "09_ngoai_ngu", {**front, "verification": "bang_tu_anh"}, articles + appendices)
    else:
        write_update(SID, "09_ngoai_ngu", review, appendices, folder)
    print(f"{SID}: {len(articles)} article sections indexed; {len(appendices)} appendix sections -> {folder}")


if __name__ == "__main__":
    main()
