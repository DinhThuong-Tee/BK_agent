"""Import the 2026 undergraduate programme catalogue (hust.edu.vn PDF): the 68 programmes with quota, admission
code, admission methods and THPT subject combinations, one Markdown table per programme group.

Read with pdfplumber words and their font: a combination printed in bold counts Toán twice (the PDF's own
footnote), so it is written **bold**. The XTTN and ĐGTD columns print "√" (a Symbol-font glyph, U+F0D6 in the
text layer; checked against the page images). Asserted: 68 rows numbered 1–68 and the quotas add up to the
PDF's "Tổng chỉ tiêu: 9.880".
"""

from pathlib import Path
import re
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._vn_pdf import load_meta, md_table, write_update

ROOT = Path(__file__).resolve().parents[2]
SID = "hd-danh-muc-ctdt-2026"
TICK = ""
GROUP = re.compile(r"^(A|B1|B2|B3|C|D)\. (.+)$")
ROW = re.compile(rf"^(\d+) (.*?) ?(\d[\d.]*) ([A-Z][A-Z0-9-]*) {TICK} {TICK} (K01.*)$")
HEADERS = ["TT", "Chương trình/ngành đào tạo", "Chỉ tiêu dự kiến", "Mã xét tuyển", "XTTN", "ĐGTD",
           "THPT (tổ hợp in đậm: Toán nhân hệ số 2)"]


def lines_with_fonts(pdf):
    """Each text line as (text, {word: is_bold}) in reading order."""
    for page in pdf.pages:
        rows = []  # bold and regular words of one table row sit up to ~2 pt apart vertically
        for word in sorted(page.extract_words(extra_attrs=["fontname"]), key=lambda w: w["top"]):
            if rows and abs(word["top"] - rows[-1][0]) <= 3:
                rows[-1][1].append(word)
            else:
                rows.append([word["top"], [word]])
        for _, words in rows:
            words = sorted(words, key=lambda w: w["x0"])
            yield " ".join(w["text"] for w in words), [(w["text"], "Bold" in w["fontname"]) for w in words]


def combos(words):
    out = []
    for text, bold in words:
        for code in re.findall(r"[A-Z]+\d+", text):
            if re.fullmatch(r"(?:K01|[A-D]\d\d|DD2)", code):
                out.append(f"**{code}**" if bold else code)
    return ", ".join(out)


def main():
    meta, _ = load_meta(SID)
    with pdfplumber.open(ROOT / "data/corpus_sources" / SID / "source.pdf") as pdf:
        lines = list(lines_with_fonts(pdf))
    groups, current, pending_name = [], None, []
    for index, (text, words) in enumerate(lines):
        group = GROUP.match(text)
        if group:
            current = [text, []]
            groups.append(current)
            continue
        row = ROW.match(text)
        if row:
            number, name, quota, code, thpt = row.groups()
            if not name:  # row 67: the name wraps around the number line
                name = " ".join(pending_name + [lines[index + 1][0]])
            name = re.sub(r" ([,.;)])", r"\1", name)  # words are re-joined with spaces; the PDF has "Hoa Kỳ, do"
            current[1].append([number, name, quota, code, "√", "√", combos(words)])
            pending_name = []
        elif current is not None and not text.startswith(("Chỉ tiêu", "TT ", "dự kiến", "Tổng", "Ghi chú")) \
                and not text.isdigit() and not (current[1] and lines[index - 1][0].startswith(current[1][-1][0] + " ")):
            pending_name.append(text)
    rows = [r for _, members in groups for r in members]
    assert [int(r[0]) for r in rows] == list(range(1, 69)), [r[0] for r in rows]
    total = sum(int(r[2].replace(".", "")) for r in rows)
    page_text = "\n".join(t for t, _ in lines)
    assert f"Tổng chỉ tiêu: {total:,}".replace(",", ".") in page_text, total
    footnote = next(t for t, _ in lines if t.startswith("Ghi chú:"))
    sections = []
    for title, members in groups:
        sections.append(f"## {title} — Danh mục chương trình đào tạo, chỉ tiêu, mã xét tuyển năm 2026\n\n"
                        + md_table(HEADERS, members)
                        + f"\n\n{footnote} XTTN: xét tuyển tài năng; ĐGTD: đánh giá tư duy (cột ghi √ là có xét theo phương thức đó)."
                        + f" Tổng chỉ tiêu cả 68 chương trình: {total:,}".replace(",", ".") + ".")
    front = {
        "source_id": SID,
        "title": "Danh mục các chương trình đào tạo, chỉ tiêu, phương thức và mã xét tuyển (2026)",
        "doc_type": "huong_dan",
        "decision_number": None,
        "issued_on": None,
        "effective_from": None,
        "supersedes": [],
        "validity": "hien_hanh",
        "applies_to": {"level": ["dai_hoc"], "cohorts": ["K71"], "programs": None},
        "source_url": meta["url"],
        "linked_from": meta.get("linked_from"),
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": "Tuyển sinh đại học năm 2026 (khóa K71): 68 chương trình. File PDF dẫn từ trang \"Các ngành/chương trình "
                 "tuyển sinh Đại học năm 2026\" (hust.edu.vn, đăng 2026-03-03, sửa 2026-05-22); file không ghi ngày ký.",
    }
    write_update(SID, "07_chuong_trinh", front, sections)
    print(f"{SID}: {len(rows)} programmes, {len(sections)} groups, total {total}")


if __name__ == "__main__":
    main()
