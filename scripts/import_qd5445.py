"""Import each article of HUST decision 5445 from the archived official PDF.

The PDF is downloaded separately from the URL below. This script only reads the
local copy and writes reviewed corpus updates; it never edits the 2026 archive.
"""

from collections import defaultdict
from pathlib import Path
import re

import pdfplumber

from scripts.importers._vn_pdf import md_table


ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "data/corpus_sources/qd5445-2025/source.pdf"
URL = "https://storage.googleapis.com/hust-files/info-portal/files/DTDH_QDQC/Hoctap/QCDT_2025_5445_QD-DHBK.pdf"  # moved from ctt.hust.edu.vn (closed); same sha256, see meta.json url_moved

# Topic keys already used by config/corpus_topics.json.
TOPICS = {
    "02_dang_ky_hoc": {10},
    "03_diem_va_danh_gia": {5, 7, 12, 32},
    "04_phuc_khao": {6},
    "05_bao_luu_thoi_hoc": {16, 25, 35, 36},
    "06_datn_tot_nghiep": {13, 14, 15, 22, 23, 24, 31, 33, 34, 44},
    "07_chuong_trinh": {17, 18},
    "11_hoc_phi": {9},
    "14_ky_luat": {20, 26},
}


GRADE_TABLE = re.compile(r"Điểm học phần theo ((?:\d+,\d÷ ?)+)\s*\nthang 10 ([\d, ]+)\nĐiểm chữ quy đổi ([A-F+ ]+)\n"
                         r"Điểm số quy đổi ([\d, ]+)\n")


def _pre_rounding(low: str, high: str) -> str:
    """Owner's rule (2026-11-23): a course score is rounded to one decimal before conversion (khoản 6), so a band
    a–b covers the unrounded scores a − 0,05 to b + 0,04. Derived, not printed in the PDF; the note says so."""
    def num(text):
        return float(text.replace(",", "."))
    def fmt(value):
        return f"{value:.2f}".replace(".", ",")
    if num(low) == 0:
        return f"dưới {fmt(num(high) + 0.05)}"
    if num(high) == 10:
        return f"từ {fmt(num(low) - 0.05)}"
    return f"{fmt(num(low) - 0.05)} – {fmt(num(high) + 0.04)}"


def grade_table(content: str) -> str:
    """Article 5 khoản 6: the PDF prints the conversion table as four flattened lines; read them back into a table.
    Every value comes from those lines (the first row gives the lower bounds, the second the upper bounds)."""
    match = GRADE_TABLE.search(content)
    assert match, "Article 5 conversion table not found"
    lows = [value.rstrip("÷").strip() for value in match[1].split()]
    highs, letters, points = match[2].split(), match[3].split(), match[4].split()
    assert len(lows) == len(highs) == len(letters) == len(points) == 9, "conversion table is not 9 columns"
    rows = [[f"{low} – {high}", _pre_rounding(low, high), letter, point]
            for low, high, letter, point in zip(lows, highs, letters, points)]
    table = md_table(["Điểm học phần thang 10 (đã làm tròn)", "Trước khi làm tròn", "Điểm chữ", "Điểm số"], rows)
    note = ("Ghi chú biên tập (2026-11-23): bảng dựng lại từ dòng bảng bị dàn phẳng khi trích PDF, giữ nguyên giá trị; "
            "cột \"Trước khi làm tròn\" suy ra từ quy tắc làm tròn tới một chữ số thập phân ở đầu khoản 6 (ví dụ 3,96 "
            "làm tròn thành 4,0 là D).")
    return content[:match.start()] + "\n" + table + "\n\n" + note + "\n\n" + content[match.end():]


# The general articles' titles do not carry the words students ask with, so they lost to other documents'
# headings (coverage audit 2026-11-25: "mấy học kỳ", "năm thứ mấy theo tín chỉ tích lũy", "quy chế nào áp dụng").
# A short subtitle names the clause topics, in the article's own words. Not for articles whose labelled sections
# carry a "(tiếp — khoản …)" suffix (Điều 5, 17): the subtitle would sit before it and break those labels.
SUBTITLES = {
    1: "quy chế đào tạo áp dụng cho sinh viên đại học, chính quy, vừa làm vừa học",
    2: "chương trình đào tạo theo tín chỉ, CTĐT tích hợp, ELITECH, thời gian và khối lượng học tập chuẩn",
    3: "một năm học gồm hai học kỳ chính và một học kỳ hè, kế hoạch học tập, tốt nghiệp sớm hoặc chậm",
    9: "nộp học phí, rút học phần, thôi học, nghỉ học tạm thời trong 7 tuần đầu học kỳ",
    12: "GPA, CPA, số tín chỉ tích lũy, xếp hạng trình độ năm học, xếp loại học lực",
}


def main():
    with pdfplumber.open(PDF) as pdf:
        assert len(pdf.pages) == 34, "Unexpected source PDF length"
        body = "\n".join(page.extract_text() or "" for page in pdf.pages[4:])
    matches = list(re.finditer(r"(?m)^Điều (\d+)\. ([^\n]+)", body))
    assert [int(m[1]) for m in matches] == list(range(1, 49)), "Missing or duplicate article"
    by_topic = defaultdict(list)
    assigned = set().union(*TOPICS.values())
    assert all(len(a & b) == 0 for a in TOPICS.values() for b in TOPICS.values() if a is not b)
    for i, match in enumerate(matches):
        number = int(match[1])
        topic = next((key for key, values in TOPICS.items() if number in values), "01_quy_che")
        content = body[match.end():matches[i + 1].start() if i + 1 < len(matches) else len(body)]
        # Printed page numbers and the next chapter label are layout, not article text.
        content = re.sub(r"(?m)^\s*\d{1,2}\s*$", "", content)
        content = re.sub(r"(?m)^CHƯƠNG [IVX]+\s*$", "", content)
        content = re.sub(r"(?m)^(?:NHỮNG QUY ĐỊNH CHUNG|ĐÀO TẠO [A-ZÀ-Ỹ ]+|TỔ CHỨC THỰC HIỆN)\s*$", "", content)
        content = re.sub(r"\n{3,}", "\n\n", content).strip()
        # A page break between a clause's lead-in ("… như sau:") and its first point "a)" split the clause across
        # two input files (Article 5 khoản 7: the pass mark "từ điểm D trở lên" lost its lead-in, 2026-11-23).
        content = re.sub(r":\n\s*\n(?=[a-zđ]\) )", ":\n", content)
        if number == 5:
            content = grade_table(content)
        assert len(content) > 60, f"Article {number} unexpectedly short"
        subtitle = f" ({SUBTITLES[number]})" if number in SUBTITLES else ""
        by_topic[topic].append(f"## Điều {number} — QĐ 5445/QĐ-ĐHBK: {match[2]}{subtitle}\n\n{content}")
    assert len(assigned) <= 48 and sum(map(len, by_topic.values())) == 48
    for topic, articles in by_topic.items():
        output = ROOT / "data/corpus_updates" / f"qd5445_{topic}.md"
        front = (
            "---\n"
            f"topic: {topic}\n"
            "status: verified_pdf\n"
            "checked_on: '2026-11-13'\n"
            f"source_url: {URL}\n"
            "decision_number: 5445/QĐ-ĐHBK\n"
            "scope: Quy chế đào tạo 2025; áp dụng theo Điều 47–48 và phạm vi từng Điều.\n"
            "---\n"
        )
        output.write_text(front + "\n\n".join(articles) + "\n", encoding="utf-8")
    print(f"Imported 48 articles into {len(by_topic)} corpus update files")


def apply_subtitles() -> int:
    """Put SUBTITLES on the article headings of the published source files data/corpus_updates/qd5445-2025/
    (written once by scripts/migrate_corpus_b.py from main()'s output; idempotent)."""
    changed = 0
    for path in sorted((ROOT / "data/corpus_updates/qd5445-2025").glob("qd5445-2025__*.md")):
        text = path.read_text(encoding="utf-8")
        for number, subtitle in SUBTITLES.items():
            pattern = re.compile(rf"(?m)^(## Điều {number} — QĐ 5445/QĐ-ĐHBK: [^\n(]+?)(?: \([^\n]*\))?$")
            text, count = pattern.subn(lambda m: f"{m[1]} ({subtitle})", text)
            changed += count
        path.write_text(text, encoding="utf-8")
    return changed


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--subtitles"]:
        print("subtitled headings:", apply_subtitles())
    else:
        main()
