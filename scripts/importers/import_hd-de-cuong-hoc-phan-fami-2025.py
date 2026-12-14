"""Import FAMI (Khoa Toán - Tin) course syllabi fetched by scripts/fetch_fami_syllabi.py.

For each course variant listed on https://fami.hust.edu.vn/de-cuong-mon-hoc/ two sections are written:
1. general information (name, code, workload, prerequisites, language, semester…) and the course
   description — from the "Thông tin chung" table (2025 template) or, for the 2024 template, the text
   of parts "1. THÔNG TIN CHUNG" and "2. MÔ TẢ HỌC PHẦN" verbatim;
2. the assessment table ("Đánh giá học phần" / "Assessment Components") as a Markdown table with cell
   text verbatim (merged cells repeated, tables continued on the next page joined; weights must add to 100).
   Decision 25c (14/11/2026): the chapter titles of the course-content table ("Nội dung"/"Content"/"Topics"
   column, including its continuation tables on later pages) are listed after the assessment table.
   Chapter numbers (Arabic or Roman) must run 1..N and N must equal the highest chapter number in the
   text layer; "Bài tập Chương N" cells are not chapter titles. Titles whose maths symbols are missing
   from the text layer are taken from CHAPTER_FIXES (copied from the page image).
Teaching methods, CLO tables, the test blueprint and the week-by-week plan are not imported.
Every number in a section must occur in that file's text layer (hand-copied chapter titles excepted).
"""

from pathlib import Path
import json
import re
import sys
import unicodedata

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._vn_pdf import md_table, write_update

ROOT = Path(__file__).resolve().parents[2]
SID = "hd-de-cuong-hoc-phan-fami-2025"
FOLDER = ROOT / "data/corpus_sources" / SID
MERGED = []  # file numbers whose assessment table had merged-cell continuation rows
SPLIT = []  # file numbers whose assessment table continues on the next page
# Per-file editorial notes (file number on the FAMI page, in page order), checked against the page images.
NOTES = {
    3: "; ô khối lượng ghi \"Credits – 3.25 ECTS\", không ghi số tín chỉ (đã xem ảnh trang 1)",
}
# (file number, chapter number) -> title as printed on the page image (text layer drops the maths).
CHAPTER_FIXES = {
    (48, 5): "Chương 5. Không gian Euclid ℝⁿ và dạng toàn phương",
    (49, 5): "Chương 5. Không gian Euclid ℝⁿ và dạng toàn phương",
    (54, 3): "Chương 3: Giải gần đúng phương trình f(x) = 0",
}
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10}
CHAPTER = re.compile(r"(?:Chương|CHƯƠNG|Chapter|CHAPTER)\s*(\d+|[IVX]+)\b\s*[.:]?\s*")
SKIP_INFO = ("Phương pháp giảng dạy", "Teaching methods", "Ghi chú: Số tiết", "Note: A class period")


def nfc(text):
    return unicodedata.normalize("NFC", text or "")


def cell(text):
    return " ".join(nfc(text).split())


WEIGHT = ("Tỉ trọng", "Tỷ trọng", "Weight")
HEADER_WORDS = WEIGHT + ("CLO", "Nội dung", "Content", "Thành phần đánh giá", "Assessment Component", "Điểm thành phần")


def load(n):
    """Tables as (page index, rows) in page order, and the whole text layer."""
    with pdfplumber.open(FOLDER / "files" / f"{n:02}.pdf") as pdf:
        tables = [(i, [[cell(c) for c in row] for row in table])
                  for i, page in enumerate(pdf.pages) for table in page.extract_tables()]
        text = nfc("\n".join(page.extract_text() or "" for page in pdf.pages))
    return tables, text


def info_rows(tables):
    """2025 template: rows of the "Tên học phần / Course Title" table as (item, value)."""
    found = [t for _, t in tables if t and t[0][0].startswith(("Tên học phần", "Course Title"))]
    if not found:
        return None
    rows, label = [], ""
    for row in found[0]:
        row = [c for c in row] + [""] * (3 - len(row))
        if row[0]:
            label = row[0]
        if any((row[0] or row[1]).startswith(s) for s in SKIP_INFO):
            continue
        if not row[0] and row[1].startswith("-"):  # workload sub-row: "- Lý thuyết (Lecture)" | "45 tiết"
            rows.append([f"{label}: {row[1].lstrip('- ')}", row[2]])
        elif row[1] or row[2]:
            rows.append([row[0] or label, " ".join(c for c in row[1:] if c)])
    return rows


def between(text, start, ends):
    m = re.search(start, text)
    assert m, start
    rest = text[m.start():]
    stop = min((e.start() for e in (re.search(p, rest[1:]) for p in ends) if e), default=None)
    assert stop is not None, (start, ends)
    return rest[:stop + 1].strip()


def description(text):
    return between(text, r"(?m)^2\.\s*(Mô tả học phần|Course description)", [r"(?m)^3\.\s"])


def old_template(text):
    """2024 template: version line + parts 1 and 2 verbatim."""
    version = re.search(r"(?m)^(Phiên bản|Version):.*$", text)
    body = between(text, r"(?m)^1\.\s*(THÔNG TIN\s+CHUNG|GENERAL INFORMATION)", [r"(?m)^3\.\s"])
    return ((version.group(0) + "\n") if version else "") + body


def assessment(tables):
    hits = [k for k, (_, t) in enumerate(tables) if t and any(w in c for c in t[0] for w in WEIGHT)]
    assert len(hits) == 1, len(hits)
    k = hits[0]
    page, table = tables[k]
    table = [list(r) for r in table]
    split = False
    if k + 1 < len(tables):  # table continued at the top of the next page
        next_page, rest = tables[k + 1]
        if (next_page == page + 1 and len(rest[0]) == len(table[0])
                and not rest[0][0].startswith(HEADER_WORDS) and not any(w in c for c in rest[0] for w in WEIGHT)):
            first = rest[0]
            if first[0] and not any(first[1:]):  # one row cut by the page break: join its text
                table[-1][0] = table[-1][0] + " " + first[0]
                rest = rest[1:]
            table += [list(r) for r in rest]
            split = True
    table = [r for r in table if not all(re.fullmatch(r"\[\d\]", c) for c in r if c)]  # drop "[1] [2] …" row
    rows, merged = [], False
    for row in table[1:]:
        if rows and not row[0]:  # continuation row of vertically merged cells: repeat the merged values
            row = [c or above for c, above in zip(row, rows[-1])]
            merged = True
        rows.append(row)
    # Weights of the top-level components must add up to 100.
    col = next(i for i, c in enumerate(table[0]) if any(w in c for w in WEIGHT))
    top = [r for r in rows if not re.match(r"A\d\.\d", r[0])] if any(r[0].startswith("A1.") for r in rows) else rows
    total = sum(float(r[col].rstrip("%").replace(",", ".")) for r in top if r[col])
    assert abs(total - 100) < 1e-6, (total, rows)
    return md_table(table[0], rows), merged, split


CONTENT_HEADS = ("Nội dung", "Content", "Topics")
NOT_CONTENT = ("Tài liệu", "Lần cập nhật", "Mã", "CLO", "STT", "Textbook")


def content_cells(tables):
    """Cells of the content column: the table whose header has "Nội dung"/"Content"/"Topics" (and no
    weight column) plus the same-width tables that continue it on the following pages."""
    out, on, width, col = [], False, None, 0
    for _, t in tables:
        head = t[0]
        if any(c.startswith(CONTENT_HEADS) for c in head) and not any(w in " ".join(head) for w in WEIGHT):
            on, width = True, len(head)
            col = next(i for i, c in enumerate(head) if c.startswith(CONTENT_HEADS))
            rows = t[1:]
        elif on and len(head) == width and not head[0].startswith(NOT_CONTENT):
            rows = t
        else:
            if on and len(head) != width:
                on = False
            continue
        out += [r[col] for r in rows if len(r) > col]
    return out


def chapters(n, tables, text):
    found = {}
    for c in content_cells(tables):
        for m in CHAPTER.finditer(c):
            if c[:m.start()].rstrip().endswith(("Bài tập", "Exercises")):
                continue  # "Bài tập Chương 6" refers to a chapter, it is not its title
            number = int(m.group(1)) if m.group(1).isdigit() else ROMAN[m.group(1)]
            rest = c[m.end():]
            # The title ends where a sub-item ("1.1", "I.1."), a part letter ("A. GIỚI HẠN"), an exercise
            # line or the next / English chapter heading begins.
            title = re.split(r"\s(?=\d+\.\d)|\s(?=[IVX]+\.\d)|\s(?=[A-E]\.\s+[A-ZĐ])|\s(?=Bài tập)|\s(?=Exercises)"
                             r"|\s?(?=(?:Chương|CHƯƠNG|Chapter|CHAPTER)\s*(?:\d|[IVX]+\b))", rest)[0].strip()
            found.setdefault(number, CHAPTER_FIXES.get((n, number), (m.group(0).strip() + " " + title).strip()))
    numbers = sorted(found)
    in_text = [int(x) if x.isdigit() else ROMAN[x]
               for x in re.findall(r"(?:Chương|CHƯƠNG|Chapter|CHAPTER)\s*(\d+|[IVX]+)\b", text)]
    assert numbers == list(range(1, len(numbers) + 1)) and max(in_text, default=0) == len(numbers), (n, numbers, in_text)
    for number in numbers:
        assert 2 < len(found[number].split()) <= 20, (n, found[number])  # not bare, not run into sub-items
    return [found[k] for k in numbers]


def main():
    meta = json.loads((FOLDER / "meta.json").read_text(encoding="utf-8"))
    sections, missing = [], []
    for f in meta["files"]:
        if "sha256" not in f:
            missing.append(f["link_text"])
            continue
        tables, text = load(f["n"])
        first = text.splitlines()[0].strip()
        code = re.match(r"MI\d{4}[A-Z]?", first).group(0)
        where = (f"file \"{f['file_name']}\" trong thư mục Drive" if "file_name" in f else "file PDF") + \
                f" của mục \"{f['link_text']}\""
        head = f"{first} ({f['link_text']})"
        rows = info_rows(tables)
        if rows:
            part1 = md_table(["Mục", "Nội dung"], rows) + "\n\n" + description(text)
        else:
            part1 = old_template(text)
        sections.append(f"## {head}: thông tin chung và mô tả — Đề cương học phần FAMI\n\n{part1}\n\n"
                        f"Ghi chú biên tập: trích từ {where} trên trang Đề cương FAMI; bỏ phần phương pháp giảng dạy, "
                        "chuẩn đầu ra, nội dung và kế hoạch giảng dạy chi tiết"
                        + (NOTES[f["n"]] if f["n"] in NOTES else "") + ".")
        part2, merged, split = assessment(tables)
        if split:
            SPLIT.append(f["n"])
        if merged:
            MERGED.append(f["n"])
        chap = chapters(f["n"], tables, text)
        fixed = {CHAPTER_FIXES[k] for k in CHAPTER_FIXES if k[0] == f["n"]}
        part2 += "\n\nCác chương trong nội dung giảng dạy:\n" + "\n".join(
            f"- {c}" + (" [đã chép tay từ ảnh trang, lớp chữ mất ký hiệu toán]" if c in fixed else "") for c in chap)
        sections.append(f"## {head}: đánh giá học phần (tỉ trọng điểm) và các chương — Đề cương học phần FAMI\n\n{part2}\n\n"
                        "Ghi chú biên tập: bảng chép nguyên văn ô của đề cương; ô trống ghi \"—\""
                        + ("; ô gộp nhiều dòng được lặp lại ở mỗi dòng" if merged else "")
                        + ("; bảng nối tiếp sang trang sau đã được ghép" if split else "")
                        + "; tên chương lấy từ cột nội dung của bảng nội dung giảng dạy (không gồm mục con).")
        page = re.sub(r"\s+", " ", text)
        for sec in sections[-2:]:
            for line in sec.splitlines():
                if line.startswith(("## ", "Ghi chú biên tập:")) or "[đã chép tay từ ảnh" in line:
                    continue
                for number in re.findall(r"\d+(?:[.,/]\d+)*", line):
                    assert number in page, (f["link_text"], number, line)
    front = {
        "source_id": SID,
        "title": "Đề cương học phần do Khoa Toán - Tin (FAMI) giảng dạy",
        "doc_type": "huong_dan",
        "decision_number": None,
        "issued_on": None,
        "effective_from": None,
        "supersedes": [],
        "validity": "chua_xac_nhan_hieu_luc",
        "applies_to": {"level": ["dai_hoc"], "cohorts": None,
                       "programs": "các học phần Toán (Giải tích, Đại số, Xác suất thống kê, Phương pháp tính) theo chương trình"},
        "source_url": meta["url"],
        "linked_from": None,
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": ("Thông tin chung, mô tả và đánh giá học phần của các đề cương liên kết từ trang FAMI "
                  "(đa số tên file ghi năm học 2025 - 2026 hoặc 2025.1; một số bản 2024). "
                  "Không có đề cương: " + "; ".join(missing) + "."),
    }
    write_update(SID, "31_hoc_phan_fami", front, sections)
    print(f"{SID}: {len(sections)} sections; missing {missing}; merged {MERGED}; split {SPLIT}")


if __name__ == "__main__":
    main()
