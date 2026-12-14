"""Import QĐ 1933/QĐ-ĐHBK-ĐT (08/9/2021): công nhận tín chỉ và chuyển đổi kết quả học phần tương đương.

Scanned PDF (7 pages) on ctt.hust.edu.vn, linked from bài viết 38101 and item 6 of the
CTSV handbook. Text comes from the proofread OCR transcript in extracted.txt.
Validity for 2026 is not confirmed: the decision cites QĐ 66/2018 (Quy chế đào tạo
2018), later replaced; QĐ 5445 Điều 11 also governs credit recognition.
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._vn_pdf import (article_sections, decision_sections, load_meta, md_table,
                                       reviewed_pages, write_update)

SID = "qd1933-2021"
LABEL = "Quy định công nhận tín chỉ và chuyển đổi kết quả học phần tương đương (QĐ 1933/2021)"


def main():
    meta, _ = load_meta(SID)
    pages = reviewed_pages(SID)
    assert sorted(pages) == list(range(1, 8))
    sections = decision_sections(pages[1].replace("\nNơi nhận:", "\nNơi nhận:"), LABEL,
                                 {1: "Ban hành Quy định", 2: "Hiệu lực và năm học áp dụng", 3: "Trách nhiệm thi hành"})
    regulation = "\n".join(pages[i] for i in (2, 3, 4)).split("Hà Nội)\n", 1)[1]
    sections += [s for _, s in article_sections(regulation, LABEL, 5)]
    rows = [line.split(" | ") for line in pages[5].splitlines()[2:]]
    rows = [[c.replace(" (ô gộp dòng 1–2)", "").replace(" (ô gộp dòng 3–4)", "").replace(" (ô gộp dòng 5–6)", "")
             .replace(" (ô gộp dòng 7–8)", "") for c in r] for r in rows]
    headers = pages[5].splitlines()[1].split(" | ")
    assert len(rows) == 8 and all(len(r) == 6 for r in rows)
    assert [r[5] for r in rows] == ["9.3", "9.3", "7.7", "7.7", "6.2", "6.2", "4.7", "4.7"]
    sections.append(f"## Phụ lục I — {LABEL}: Bảng quy đổi thang điểm\n\n"
                    "[đã chép tay từ ảnh trang 5] Bảng dùng để ghi điểm học phần được công nhận (Điều 2 khoản 4). Cột cuối là ô gộp hai dòng "
                    "trong bản gốc, được lặp lại ở mỗi dòng.\n\n" + md_table(headers, rows))
    for number, page in ((2, 6), (3, 7)):
        title, *rest = pages[page].splitlines()
        name = title.split(" — ")[1].capitalize().replace("đối tác", "đối tác")
        sections.append(f"## Phụ lục {'II' if number == 2 else 'III'} — {LABEL}: {name}\n\n"
                        "Tóm tắt các mục của mẫu đơn (bản gốc là biểu mẫu để điền):\n\n" + "\n".join(rest))
    front = {
        "source_id": SID,
        "title": "Quy định công nhận tín chỉ và chuyển đổi kết quả học phần tương đương",
        "doc_type": "quy_dinh",
        "decision_number": "1933/QĐ-ĐHBK-ĐT",
        "issued_on": "2021-09-08",
        "effective_from": "ngày ký; năm học 2021-2022",
        "supersedes": [],
        "validity": "hien_hanh",  # user decision 14/11/2026 (notes/can-quyet-dinh.md mục 2–3)
        "applies_to": {"level": ["dai_hoc", "thac_si", "tien_si"], "cohorts": None,
                       "programs": "người học tham gia chương trình trao đổi, hợp tác (Điều 1)"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "ocr_da_soat",
        "scope": "Quyết định Điều 1–3, Quy định Điều 1–5, Phụ lục I bảng quy đổi; Phụ lục II–III mẫu đơn (tóm tắt mục).",
    }
    write_update(SID, "07_chuong_trinh", front, sections)
    print(f"{SID}: 5 articles, appendix table 8 rows")


if __name__ == "__main__":
    main()
