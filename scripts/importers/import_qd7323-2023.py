"""Import QĐ 7323/QĐ-ĐHBK (21/8/2023): Hướng dẫn quy đổi tín chỉ ĐHBK Hà Nội sang ECTS.

Scanned PDF (4 pages) on ctt.hust.edu.vn (bài viết 43401). The conversion table (mục 2.2,
pages 3–4) was unreadable by OCR and is re-typed from the page images. Cells kept verbatim,
including "2.83 ECTS" vs "2,84 ECTS" for 85 giờ and "440" without "giờ".
"""

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import decision_sections, load_meta, md_table, reviewed_pages, write_update

SID = "qd7323-2023"
LABEL = "Hướng dẫn quy đổi tín chỉ sang ECTS (QĐ 7323/2023)"


def main():
    meta, _ = load_meta(SID)
    pages = reviewed_pages(SID)
    sections = decision_sections(pages[1], LABEL, {1: "Ban hành Hướng dẫn", 2: "Hiệu lực", 3: "Trách nhiệm thi hành"})
    text = "\n".join(pages[i] for i in (2, 3)).split("Bách khoa Hà Nội)\n", 1)[1]
    text = text.split("2.2. Bảng quy đổi", 1)[0]
    note = re.search(r"Chú thích 1: [^\n]+", pages[3])[0]
    parts = re.split(r"(?m)^(1\.1|1\.2|2\.1)\. ([^\n]+)\n", text)
    sections.append(f"## Mục 1.1 — {LABEL}: {parts[2].strip()}\n\n{normalize_pdf_lines(parts[3].strip())}")
    sections.append(f"## Mục 1.2 — {LABEL}: {parts[5].strip()}\n\n{normalize_pdf_lines(parts[6].split('2. Quy đổi')[0].strip())}\n\n{note}")
    sections.append(f"## Mục 2.1 — {LABEL}: {parts[8].strip()}\n\n{normalize_pdf_lines(parts[9].strip())}")
    rows, group = [], None
    lines = pages[4].splitlines()
    headers = ["Loại học phần"] + lines[0].split(" | ")
    for line in lines[1:]:
        if line.startswith("[nhóm] "):
            group = line[7:].rstrip(":")
            continue
        rows.append([group] + line.split(" | "))
    assert len(rows) == 18 and all(len(r) == 5 for r in rows)
    sections.append(f"## Mục 2.2 — {LABEL}: Bảng quy đổi TC tương đương giữa ĐHBK Hà Nội và trường Đại học ở CHLB Đức\n\n"
                    "[đã chép tay từ ảnh trang 3–4] Phân bố TC(LT-BT-TN-TH) như mục 1.1; cột \"Thời lượng ECTS\" là ô gộp "
                    "trong bản gốc, được lặp lại ở mỗi dòng.\n\n" + md_table(headers, rows)
                    + "\n\nGhi chú biên tập: số liệu chép đúng như bản gốc, không sửa. Bản gốc có chỗ không thống nhất: "
                    "cùng 85 giờ nhưng một dòng ghi \"2.83 ECTS\" (dấu chấm), một dòng ghi \"2,84 ECTS\"; dòng 8(0-0-16-16) "
                    "ghi \"440\" không kèm chữ \"giờ\". Có thể là lỗi gõ trong bản gốc; cần đối chiếu với Ban Đào tạo khi dùng.")
    assert "2.83" in sections[-1] and "2,84" in sections[-1]
    body = "\n".join(sections)
    assert "= 140 giờ" in body and "1 ECTS = 27 giờ học" in body
    front = {
        "source_id": SID,
        "title": "Hướng dẫn quy đổi tương đương tín chỉ học tập sang hệ thống ECTS",
        "doc_type": "huong_dan",
        "decision_number": "7323/QĐ-ĐHBK",
        "issued_on": "2023-08-21",
        "effective_from": "ngày ký (Quyết định Điều 2)",
        "supersedes": [],
        "validity": "chua_xac_nhan_hieu_luc",
        "applies_to": {"level": ["dai_hoc", "thac_si"], "cohorts": None, "programs": "quy đổi TC sang ECTS"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "ocr_da_soat",
        "scope": "Quyết định Điều 1–3 và Hướng dẫn mục 1–2, bảng quy đổi 18 dòng.",
    }
    write_update(SID, "07_chuong_trinh", front, sections)
    print(f"{SID}: decision + 4 parts, table {len(rows)} rows")


if __name__ == "__main__":
    main()
