"""Import Quy định về một số nội dung vi phạm và khung xử lý kỷ luật đối với sinh viên (2026).

Source: signed PDF on Google Drive (6 pages), linked from
https://ctsv.hust.edu.vn/so-tay-sv/141/quy-che-cong-tac-sinh-vien-2026.
The published PDF leaves the decision number blank. Pages 2–6 hold one table
(4 groups, 31 violations); every cell was compared with pages/page-2..6.png.
"""

from pathlib import Path
import re
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import (corpus_vocabulary, load_meta, md_table, page_texts,
                                       repair_vietnamese, verify_repairs, write_update)

SID = "hd-khung-ky-luat-2026"
TOPIC = "14_ky_luat"
LABEL = "Khung xử lý kỷ luật sinh viên 2026"
HEADERS = ["TT", "Nội dung vi phạm", "Khiển trách", "Cảnh cáo", "Đình chỉ học tập có thời hạn",
           "Buộc thôi học", "Ghi chú"]
GROUP_SIZES = {"I": 11, "II": 4, "III": 6, "IV": 10}
LEGEND = ("Các cột hình thức ghi lần vi phạm (của cùng một hành vi, tính trong cả khóa học) "
          "thì áp dụng hình thức đó; ô '—' là ô bảng gốc để trống, tức không quy định lần vi phạm "
          "cho hình thức này. Với hành vi chỉ có ghi chú, hình thức xử lý theo cột Ghi chú.")


def clean(cell):
    return re.sub(r"\s+", " ", cell or "").strip()


def read_table(pdf):
    groups, current = {}, None
    for page in pdf.pages[1:6]:
        for row in page.extract_tables()[0]:
            row = [clean(c) for c in row]
            if row[0] in ("TT", "") and row[1] in ("Nội dung vi phạm", "Khiển trách", ""):
                continue  # header rows
            group = re.match(r"^([IV]+)\. (.+)$", row[0])
            if group:
                current = group[1]
                groups[current] = {"title": group[2], "rows": []}
                continue
            assert current and re.fullmatch(r"\d+", row[0]), row
            groups[current]["rows"].append([f"{current}.{row[0]}"] + row[1:])
    assert {k: len(v["rows"]) for k, v in groups.items()} == GROUP_SIZES
    for g in groups.values():
        for i, row in enumerate(g["rows"], 1):
            assert row[0].endswith(f".{i}") and len(row) == 7, row
    return groups


def spot_checks(groups):
    """Cells compared against the page images (see verify.md)."""
    row = {r[0]: r for g in groups.values() for r in g["rows"]}
    assert row["I.1"][2:6] == ["Lần 2", "Lần 3", "", ""]
    assert row["I.5"][4:7] == ["Lần 1", "Lần 2", "Lần 1: đình chỉ 1 học kỳ"]
    assert row["I.7"][6] == "Lần 1: đình chỉ 1 năm học"
    assert row["I.10"][2:6] == ["", "", "", "Lần 1"]
    assert row["II.1"][2:7] == ["Lần 1", "Lần 2", "Lần 3", "", "Lần 3: đình chỉ 1 học kỳ"]
    assert row["III.1"][2:6] == ["Lần 3", "Lần 4", "", ""]
    assert row["III.2"][2:6] == ["Lần 1", "Lần 2", "Lần 3", "Lần 4"]
    assert row["IV.5"][2:6] == ["", "Lần 1", "Lần 2", "Lần 3"]
    assert row["IV.5"][6].startswith("Lần 2: đình chỉ 1 năm học")
    assert row["IV.6"][6] == "Tùy theo mức độ, xử lý từ cảnh cáo đến buộc thôi học"
    assert row["IV.10"][1] == "Sử dụng ma túy"


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 6
        raw = "\n".join(page_texts(pdf))
        groups = read_table(pdf)
    text, changes = repair_vietnamese(raw)
    assert not changes, changes
    verify_repairs(raw, text, corpus_vocabulary(exclude_source=SID))
    spot_checks(groups)

    head = text.split("QUY ĐỊNH VỀ MỘT SỐ NỘI DUNG VI PHẠM", 1)[0]
    lead = head.split("GIÁM ĐỐC ĐẠI HỌC BÁCH KHOA HÀ NỘI", 1)[1].split("QUYẾT ĐỊNH:", 1)[0].strip()
    decision = head.split("QUYẾT ĐỊNH:", 1)[1].split("Nơi nhận:", 1)[0]
    parts = re.split(r"(?m)^Điều (\d)\. ", decision)
    assert parts[1::2] == ["1", "2"]
    titles = {1: "Ban hành Quy định về một số nội dung vi phạm và khung xử lý kỷ luật đối với sinh viên",
              2: "Hiệu lực và trách nhiệm thi hành Quyết định"}
    sections = []
    for number, body in zip(parts[1::2], parts[2::2]):
        body = normalize_pdf_lines(body.strip())
        if number == "1":
            body += f"\n\n**Căn cứ ban hành:** {normalize_pdf_lines(lead)}"
        sections.append(f"## Quyết định ban hành, Điều {number} — {LABEL}: {titles[int(number)]}\n\n{body}")

    intro = text.split("của Giám đốc Đại học Bách khoa Hà Nội)", 1)[1].split("Số lần vi phạm*", 1)[0]
    footnote = text.rsplit("*Số lần vi phạm", 1)[1]
    sections.append(
        f"## Phạm vi và cách đọc khung — {LABEL}: Quy định về một số nội dung vi phạm và khung xử lý kỷ luật\n\n"
        f"{normalize_pdf_lines(intro.strip())}\n\n"
        f"*Số lần vi phạm {normalize_pdf_lines(footnote.strip())}\n\n"
        "Bảng chia 4 nhóm: I. liêm chính học thuật (11 hành vi); II. hồ sơ, giấy tờ và thông tin sinh viên "
        "(4 hành vi); III. đạo đức, lối sống và văn hóa học đường (6 hành vi); IV. an ninh trật tự, pháp luật "
        "và tệ nạn xã hội (10 hành vi). Hình thức kỷ luật và trình tự xét kỷ luật theo Điều 30–32 "
        "Quy chế công tác sinh viên (QĐ 10370/QĐ-ĐHBK).")
    for key, group in groups.items():
        title = group["title"][0].upper() + group["title"][1:]
        sections.append(f"## Nhóm {key} — {LABEL}: {title}\n\n{LEGEND}\n\n{md_table(HEADERS, group['rows'])}")

    front = {
        "source_id": SID,
        "title": "Quy định về một số nội dung vi phạm và khung xử lý kỷ luật đối với sinh viên Đại học Bách khoa Hà Nội",
        "doc_type": "quy_dinh",
        "decision_number": None,
        "issued_on": None,
        "effective_from": "ngày ký (Điều 2 Quyết định ban hành; chữ ký số ngày 27–28/08/2026)",
        "supersedes": [],
        "validity": "hien_hanh",
        "applies_to": {"level": ["dai_hoc"],
                       "cohorts": "số lần vi phạm tính trong cả khóa học",
                       "programs": "sinh viên Đại học Bách khoa Hà Nội theo Quy chế công tác sinh viên"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "bang_tu_anh",
        "scope": "Toàn văn 6 trang: Quyết định ban hành Điều 1–2, lời dẫn, bảng 4 nhóm với 31 hành vi vi phạm và chú thích.",
    }
    write_update(SID, TOPIC, front, sections)
    print(f"{SID}: groups {[len(g['rows']) for g in groups.values()]}, "
          f"{sum(len(g['rows']) for g in groups.values()) * len(HEADERS)} table cells")


if __name__ == "__main__":
    main()
