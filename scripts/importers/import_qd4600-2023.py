"""Import Quy chế đào tạo 2023 (QĐ 4600/QĐ-ĐHBK ngày 09/6/2023) — superseded.

QĐ 5445/QĐ-ĐHBK (Điều 48 khoản 1) replaces this regulation from HK1 2025-2026
for all cohorts, so every section is marked `khoa_cu` and headed "đã được thay thế".
Kept for questions about the rule that applied before 2025-2026.

Text PDF, 32 pages (pages 1–3 table of contents). Body text is 13 pt; the six
footnotes (pages 4–5) are 8.5/10 pt and their superscript markers 6.5 pt — they
are split off by font size and appended to the article that cites them. Eight
tables were compared with page images (see verify.md).
"""

from collections import defaultdict
from pathlib import Path
import re
import sys

import pdfplumber
from pdfplumber.utils import extract_text

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import load_meta, md_table, repair_vietnamese, write_update

SID = "qd4600-2023"
LABEL = "Quy chế đào tạo 2023 (QĐ 4600/QĐ-ĐHBK, đã được thay thế)"

TOPICS = {
    "02_dang_ky_hoc": [10, 21],
    "03_diem_va_danh_gia": [5, 7, 12],
    "04_phuc_khao": [6],
    "05_bao_luu_thoi_hoc": [16, 19, 25],
    "06_datn_tot_nghiep": [13, 14, 15, 22, 23, 24],
    "07_chuong_trinh": [2, 8, 11, 17, 18],
    "11_hoc_phi": [9],
    "14_ky_luat": [20, 26],
    "33_sau_dai_hoc": list(range(27, 46)),
    "01_quy_che": [1, 3, 4, 46, 47],
}


def transpose(rows):
    """A horizontal table (label in column 1) as a vertical Markdown table."""
    return md_table([r[0] for r in rows], [list(col) for col in zip(*(r[1:] for r in rows))])


# (exact text block in the body, Markdown table). Values checked against page images.
TABLES = [
    ("Khối lượng\nChương trình Người học Thời gian\ntối thiểu\nCử nhân Tốt nghiệp THPT 4 năm 132 tín chỉ\n"
     "Tốt nghiệp cử nhân 2 năm 60 tín chỉ\nThạc sĩ Tốt nghiệp cử nhân theo\n1,5 năm 48 tín chỉ\n"
     "chương trình tích hợp\nTốt nghiệp thạc sĩ 3 năm 90 tín chỉ\nTiến sĩ\nTốt nghiệp đại học 4 năm 120 tín chỉ\n"
     "Tốt nghiệp cử nhân theo\nKỹ sư 1,5 năm 48 tín chỉ\nchương trình tích hợp",
     md_table(["Chương trình", "Người học", "Thời gian", "Khối lượng tối thiểu"], [
         ["Cử nhân", "Tốt nghiệp THPT", "4 năm", "132 tín chỉ"],
         ["Thạc sĩ", "Tốt nghiệp cử nhân", "2 năm", "60 tín chỉ"],
         ["Thạc sĩ", "Tốt nghiệp cử nhân theo chương trình tích hợp (chú thích 5)", "1,5 năm", "48 tín chỉ"],
         ["Tiến sĩ", "Tốt nghiệp thạc sĩ", "3 năm", "90 tín chỉ"],
         ["Tiến sĩ", "Tốt nghiệp đại học", "4 năm", "120 tín chỉ"],
         ["Kỹ sư (chú thích 6)", "Tốt nghiệp cử nhân theo chương trình tích hợp", "1,5 năm", "48 tín chỉ"]])),
    ("Số lần vắng mặt: 0 1-2 3-4 ≥ 5\nĐiểm quá trình được cộng/trừ: +1 0 -1 -2",
     transpose([["Số lần vắng mặt", "0", "1-2", "3-4", "≥ 5"],
                ["Điểm quá trình được cộng/trừ", "+1", "0", "-1", "-2"]])),
    ("Điểm học phần theo 0,0÷ 4,0÷ 5,0÷ 5,5÷ 6,5÷ 7,0÷ 8,0÷ 8,5÷ 9,5÷\nthang 10 3,9 4,9 5,4 6,4 6,9 7,9 8,4 9,4 10\n"
     "Điểm chữ quy đổi F D D+ C C+ B B+ A A+\nĐiểm số quy đổi 0 1 1,5 2,0 2,5 3,0 3,5 4,0 4,0",
     transpose([["Điểm học phần theo thang 10", "0,0÷3,9", "4,0÷4,9", "5,0÷5,4", "5,5÷6,4", "6,5÷6,9",
                 "7,0÷7,9", "8,0÷8,4", "8,5÷9,4", "9,5÷10"],
                ["Điểm chữ quy đổi", "F", "D", "D+", "C", "C+", "B", "B+", "A", "A+"],
                ["Điểm số quy đổi", "0", "1", "1,5", "2,0", "2,5", "3,0", "3,5", "4,0", "4,0"]])),
    ("Số TCTL < 32 32 - 63 64 - 95 96 -127 ≥ 128\nTrình độ Năm thứ nhất Năm thứ hai Năm thứ ba Năm thứ tư Năm thứ năm",
     transpose([["Số TCTL", "< 32", "32 - 63", "64 - 95", "96 -127", "≥ 128"],
                ["Trình độ", "Năm thứ nhất", "Năm thứ hai", "Năm thứ ba", "Năm thứ tư", "Năm thứ năm"]])),
    ("GPA hoặc CPA < 1,0 1,0-1,99 2,0-2,49 2,5-3,19 3,2-3,59 3,6-4,0\nXếp loại Kém Yếu Trung bình Khá Giỏi Xuất sắc",
     transpose([["GPA hoặc CPA", "< 1,0", "1,0-1,99", "2,0-2,49", "2,5-3,19", "3,2-3,59", "3,6-4,0"],
                ["Xếp loại", "Kém", "Yếu", "Trung bình", "Khá", "Giỏi", "Xuất sắc"]])),
    ("Dải điểm thang Công thức quy đổi\nDải điểm thang 4\n10 tương đương Điểm thang 10 = Điểm thang 4 × a + b\n"
     "2,0 đến cận 2,5 5,5 đến cận 7,0 a = 3,00; b = −0,5\n2,5 đến cận 3,2 7,0 đến cận 8,0 a = 1,42; b = 3,45\n"
     "3,2 đến cận 3,6 8,0 đến cận 9,0 a = 2,50; b = 0.00\n3,6 đến tròn 4,0 9,0 đến tròn 10 a = 2,50; b = 0.00",
     md_table(["Dải điểm thang 4", "Dải điểm thang 10 tương đương",
               "Công thức quy đổi: Điểm thang 10 = Điểm thang 4 × a + b"], [
         ["2,0 đến cận 2,5", "5,5 đến cận 7,0", "a = 3,00; b = −0,5"],
         ["2,5 đến cận 3,2", "7,0 đến cận 8,0", "a = 1,42; b = 3,45"],
         ["3,2 đến cận 3,6", "8,0 đến cận 9,0", "a = 2,50; b = 0.00"],
         ["3,6 đến tròn 4,0", "9,0 đến tròn 10", "a = 2,50; b = 0.00"]])),
    ("CPA 2,0 - 2,49 2,5 - 3,19 3,2 - 3,59 3,6 - 4,0\nXếp loại Trung bình Khá Giỏi Xuất sắc",
     transpose([["CPA", "2,0 - 2,49", "2,5 - 3,19", "3,2 - 3,59", "3,6 - 4,0"],
                ["Xếp loại", "Trung bình", "Khá", "Giỏi", "Xuất sắc"]])),
]

# Footnote number -> (article, the phrase it annotates).
FOOTNOTE_TARGETS = {1: (1, "các quy chế đào tạo do Bộ GDĐT ban hành"), 2: (1, "như trên"), 3: (1, "như trên"),
                    4: (2, "Danh mục thống kê ngành đào tạo"), 5: (2, "chương trình tích hợp cử nhân-thạc sĩ"),
                    6: (2, "chương trình tích hợp cử nhân-kỹ sư")}


def read_pdf(path):
    """Body text (13 pt etc.) and footnote text (8.5/10 pt) per page; superscript markers dropped."""
    bodies, notes = [], []
    with pdfplumber.open(path) as pdf:
        assert len(pdf.pages) == 32
        for page in pdf.pages:
            sizes = [(round(c["size"], 1), c) for c in page.chars]
            body = extract_text([c for s, c in sizes if s not in (6.5, 8.5, 10.0)])
            lines = body.splitlines()
            if lines and re.fullmatch(r"\d{1,2}", lines[0].strip()):
                lines = lines[1:]  # printed page number
            bodies.append("\n".join(lines))
            notes.append(extract_text([c for s, c in sizes if s == 10.0]))
    return bodies, notes


def footnotes(notes):
    text = re.sub(r"\s*\n\s*", " ", " ".join(notes[3:5])).strip()
    starts = ["Quy chế đào tạo trình độ đại học", "Quy chế tuyển sinh và đào tạo trình độ thạc sĩ",
              "Quy chế tuyển sinh và đào tạo trình độ tiến sĩ", "Danh mục thống kê ngành đào tạo",
              "Chương trình đào tạo cử nhân-thạc sĩ tích hợp", "Chương trình đào tạo cử nhân-kỹ sư tích hợp"]
    positions = [text.index(s) for s in starts]
    assert positions == sorted(positions) and positions[0] == 0
    assert not any("".join(n.split()) for i, n in enumerate(notes) if i not in (3, 4))
    return {i + 1: text[p:(positions[i + 1] if i + 1 < len(positions) else len(text))].strip()
            for i, p in enumerate(positions)}


def main():
    meta, source = load_meta(SID)
    bodies, notes = read_pdf(source)
    notes_by_number = footnotes(notes)
    text = "\n".join(bodies[3:])
    repaired, changes = repair_vietnamese(text)
    assert not changes, changes[:5]
    # Superscript markers sat before the full stop; drop the space they leave.
    text = text.replace("do Bộ Giáo dục và Đào tạo (Bộ GDĐT) ban hành .", "do Bộ Giáo dục và Đào tạo (Bộ GDĐT) ban hành.")
    text = text.replace("quản lý .", "quản lý.")
    tables = {}
    for index, (raw, table) in enumerate(TABLES):
        assert text.count(raw) == 1, raw[:60]
        token = f"@@TABLE{index}@@"
        text = text.replace(raw, token)
        tables[token] = table

    chapters = {m.start(): f"Chương {m[1]}: {m[2].strip().capitalize()}"
                for m in re.finditer(r"(?m)^CHƯƠNG ([IVX]+)\n([^\n]+)$", text)}
    heads = list(re.finditer(r"(?m)^Điều (\d+)\. ([^\n]+)", text))
    assert [int(m[1]) for m in heads] == list(range(1, 48)), [m[1] for m in heads]
    topic_of = {n: t for t, ns in TOPICS.items() for n in ns}
    assert sorted(topic_of) == list(range(1, 48))
    by_topic = defaultdict(list)
    for i, match in enumerate(heads):
        number = int(match[1])
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        body = text[match.end():end]
        body = re.sub(r"(?m)^CHƯƠNG [IVX]+\n[^\n]+\n?", "", body).strip()
        if number == 47:
            body = body.split("KT. GIÁM ĐỐC")[0].strip()
        parts = re.split(r"(@@TABLE\d@@)", body)
        body = "\n\n".join(tables[p] if p in tables else normalize_pdf_lines(p.strip()) for p in parts if p.strip())
        cited = [n for n, (article, _) in FOOTNOTE_TARGETS.items() if article == number]
        if cited:
            body += "\n\nChú thích của văn bản:\n" + "\n".join(f"- ({n}) {notes_by_number[n]}" for n in cited)
        chapter = [name for pos, name in chapters.items() if pos < match.start()][-1]
        by_topic[topic_of[number]].append(
            f"## Điều {number} — {LABEL}: {match[2].strip()}\n\nThuộc {chapter}.\n\n{body}")

    used = sum(1 for t in tables if any(tables[t] in s for v in by_topic.values() for s in v))
    assert used == len(TABLES), used
    front = {
        "source_id": SID,
        "title": "Quy chế đào tạo 2023",
        "doc_type": "quy_che",
        "decision_number": "4600/QĐ-ĐHBK",
        "issued_on": "2023-06-09",
        "effective_from": "năm học 2023-2024; bị QĐ 5445 thay thế từ HK1 2025-2026",
        "supersedes": ["Các quy chế, quy định về đào tạo trước đây trái với Quy chế này (Điều 47 khoản 2)"],
        "validity": "khoa_cu",
        "applies_to": {"level": ["dai_hoc", "kscs", "thac_si", "tien_si"],
                       "cohorts": "đến hết năm học 2024-2025",
                       "programs": "chính quy, vừa làm vừa học (Điều 1)"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": "Toàn văn Quy chế Chương I–VI, Điều 1–47 (trang 4–32); không gồm mục lục.",
    }
    folder = "data/corpus_updates" if "--index" in sys.argv else "data/corpus_review"
    for topic, sections in sorted(by_topic.items()):
        write_update(SID, topic, front, sections, folder)
    print(f"{SID}: 47 articles, {len(TABLES)} tables, {len(notes_by_number)} footnotes in {len(by_topic)} topics")


if __name__ == "__main__":
    main()
