"""Import Quy định miễn, giảm học phí, hỗ trợ chi phí học tập, hỗ trợ học tập (2025).

Source: signed PDF (19 pages) on Google Drive, linked from the CTSV handbook
https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung (item 10).
The PDF leaves the decision number blank ("Số: /QĐ-ĐHBK … năm 2025"); the page-1
digital signatures are dated 03–06/10/2025. Điều 2 of the decision: effective on
signing, applied from năm học 2025-2026, replaces QĐ 5776/QĐ-ĐHBK ngày 18/7/2023.
Page 9 is blank. Phụ lục V (pages 15–19) tables compared with page images.
"""

from pathlib import Path
import re
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import load_meta, md_table, page_texts, repair_vietnamese, write_update

SID = "hd-mien-giam-hoc-phi-2025"
TOPIC = "11_hoc_phi"
LABEL = "Quy định miễn, giảm học phí và hỗ trợ học tập 2025"
ROWS_PER_SECTION = 21


def appendix_v(pdf):
    """Return (part I rows, part II rows) of Phụ lục V: [TT, Chương trình, Nhóm ngành, Số TCHP]."""
    rows = []
    for index in range(14, 19):
        for table in pdf.pages[index].extract_tables():
            for row in table:
                row = [re.sub(r"\s+", " ", c or "").strip() for c in row]
                if row[0] != "TT":
                    rows.append(row)
    split = next(i for i, r in enumerate(rows) if r[0] == "1" and i > 0)
    part1, part2 = rows[:split], rows[split:]
    assert [int(r[0]) for r in part1] == list(range(1, 83)), "part I numbering"
    assert [int(r[0]) for r in part2] == list(range(1, 71)), "part II numbering"
    assert all(r[2] in {"I", "III", "IV", "V", "VII"} and r[3].isdigit() for r in rows)
    # Spot cells compared with pages/page-15..19.png.
    cell = {("I", r[0]): r for r in part1} | {("II", r[0]): r for r in part2}
    assert cell[("I", "2")][1:] == ["CTTT Phân tích kinh doanh", "III", "69"]
    assert cell[("I", "72")][1:] == ["Quản lý công nghiệp (EM-NU)", "V", "49"]
    assert cell[("II", "31")][1:] == ["CTTT Kỹ thuật y sinh", "V", "72"]
    assert cell[("II", "70")][1:] == ["Tiếng Trung Khoa học và Công nghệ", "VII", "56"]
    return part1, part2


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 19
        texts = page_texts(pdf)
        part1, part2 = appendix_v(pdf)
    raw = "\n".join(texts[:8])
    text, changes = repair_vietnamese(raw)
    assert not changes, changes[:5]

    sections = []
    # --- Quyết định ban hành ---
    head, regulation = text.split("của Giám đốc Đại học Bách khoa Hà Nội)", 1)
    lead = head.split("GIÁM ĐỐC ĐẠI HỌC BÁCH KHOA HÀ NỘI", 1)[1].split("QUYẾT ĐỊNH:", 1)[0].strip()
    decision = head.split("QUYẾT ĐỊNH:", 1)[1].split("Nơi nhận:", 1)[0]
    parts = re.split(r"(?m)^Điều (\d)\. ", decision)
    assert parts[1::2] == ["1", "2", "3"], parts[1::2]
    titles = {1: "Ban hành Quy định", 2: "Hiệu lực, năm học áp dụng và văn bản bị thay thế",
              3: "Trách nhiệm thi hành"}
    for number, body in zip(parts[1::2], parts[2::2]):
        body = normalize_pdf_lines(body.strip())
        if number == "1":
            body += (f"\n\n**Căn cứ ban hành:** {normalize_pdf_lines(lead)}\n\n"
                     "Bản PDF công bố để trống số và ngày quyết định; các chữ ký số trên trang 1 ghi ngày 03–06/10/2025.")
        sections.append(f"## Quyết định ban hành, Điều {number} — {LABEL}: {titles[int(number)]}\n\n{body}")

    # --- Quy định Điều 1–13 ---
    chapters = {m.start(): f"Chương {m[1]}: {' '.join(m[2].split()).capitalize()}"
                for m in re.finditer(r"(?m)^Chương ([IVX]+)\n((?:[A-ZĐÀ-Ỹ ,\-]+\n)+)", regulation)}
    heads = list(re.finditer(r"(?m)^Điều (\d+)\. ([^\n]+)(?:\n(?=[a-zđàáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ])([^\n]+))?", regulation))
    assert [int(m[1]) for m in heads] == list(range(1, 14)), [m[1] for m in heads]
    for i, match in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(regulation)
        body = regulation[match.end():end]
        body = re.sub(r"(?m)^Chương [IVX]+\n(?:[A-ZĐÀ-Ỹ ,\-]+\n)+", "", body).strip()
        title = match[2].strip() + (" " + match[3].strip() if match[3] else "")
        chapter = [name for pos, name in chapters.items() if pos < match.start()][-1]
        sections.append(f"## Điều {match[1]} — {LABEL}: {title}\n\nThuộc {chapter}.\n\n"
                        f"{normalize_pdf_lines(body)}")

    # --- Phụ lục I–IV: mẫu đơn (text pages 10–14) ---
    forms = repaired_pages(texts, range(9, 14))
    names = ["Phụ lục I", "Phụ lục II", "Phụ lục III", "Phụ lục IV"]
    starts = [forms.index(n + "\n") for n in names]
    for k, name in enumerate(names):
        chunk = forms[starts[k]:starts[k + 1] if k + 1 < len(names) else len(forms)]
        lines = chunk.splitlines()
        title = lines[1].strip()
        # Drop the repeated "(Kèm theo Quy định … của Giám đốc …)" caption.
        body = re.sub(r"\(Kèm theo Quy định.*?của Giám đốc Đại học Bách khoa Hà Nội\)\n", "",
                      "\n".join(lines[2:]), flags=re.S)
        body = re.sub(r"[.…]{4,}", "……", body)
        sections.append(f"## {name} — {LABEL}: {title.capitalize()}\n\n"
                        f"Mẫu kèm theo Quy định (Điều 10 nêu hồ sơ dùng mẫu này).\n\n{normalize_pdf_lines(body)}")

    # --- Phụ lục V: số tín chỉ học phí ---
    headers = ["TT", "Chương trình đào tạo", "Nhóm ngành", "Số TCHP"]
    for part, rows, scope in (("I", part1, "từ Khóa 69 trở về trước"), ("II", part2, "từ Khóa 70 trở đi")):
        for start in range(0, len(rows), ROWS_PER_SECTION):
            chunk = rows[start:start + ROWS_PER_SECTION]
            sections.append(
                f"## Phụ lục V phần {part} (TT {chunk[0][0]}–{chunk[-1][0]}) — {LABEL}: "
                f"Số tín chỉ học phí các chương trình đào tạo {scope}\n\n"
                f"Danh mục số tín chỉ học phí (TCHP) của các chương trình đào tạo {scope} "
                f"(Phụ lục V kèm theo Quy định).\n\n{md_table(headers, chunk)}")

    front = {
        "source_id": SID,
        "title": "Quy định về việc miễn, giảm học phí, hỗ trợ chi phí học tập, hỗ trợ học tập cho sinh viên Đại học Bách khoa Hà Nội",
        "doc_type": "quy_dinh",
        "decision_number": None,
        "issued_on": "2025-10-06",
        "effective_from": "ngày ký; áp dụng từ năm học 2025-2026 (Quyết định Điều 2)",
        "supersedes": ["Quy định miễn, giảm học phí, hỗ trợ chi phí học tập, hỗ trợ học tập ban hành theo QĐ 5776/QĐ-ĐHBK ngày 18/7/2023 (Quyết định Điều 2)"],
        "validity": "hien_hanh",
        "applies_to": {"level": ["dai_hoc"], "cohorts": "tất cả các khóa đang học",
                       "programs": "đại học hệ chính quy văn bằng thứ nhất (Điều 2 khoản 2)"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "bang_tu_anh",
        "scope": "Toàn văn 19 trang: Quyết định Điều 1–3, Quy định Chương I–V Điều 1–13, Phụ lục I–IV (mẫu đơn) và Phụ lục V (152 dòng số tín chỉ học phí).",
    }
    write_update(SID, TOPIC, front, sections)
    print(f"{SID}: 13 articles, 4 forms, Phụ lục V {len(part1)}+{len(part2)} rows; {len(sections)} sections")


def repaired_pages(texts, pages):
    raw = "\n".join(texts[i] for i in pages)
    text, changes = repair_vietnamese(raw)
    assert not changes, changes[:5]
    return text


if __name__ == "__main__":
    main()
