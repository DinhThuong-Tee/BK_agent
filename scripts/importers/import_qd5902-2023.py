"""Import QĐ 5902/QĐ-ĐHBK (21/7/2023): mức học phí các học phần Giáo dục thể chất.

Scanned one-page PDF on ctt.hust.edu.vn (bài viết 41375). Number and date are handwritten.
The 2026-2027 fee decision (qd12006-2026, Phụ lục II mục I) keeps the same conversion
(1 TCHT GDTC = 1,5 TCHP).
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._vn_pdf import decision_sections, load_meta, reviewed_pages, write_update

SID = "qd5902-2023"
LABEL = "Học phí học phần Giáo dục thể chất (QĐ 5902/2023)"


def main():
    meta, _ = load_meta(SID)
    pages = reviewed_pages(SID)
    sections = decision_sections(pages[1], LABEL, {1: "Quy đổi tín chỉ học phí GDTC", 2: "Thời điểm áp dụng",
                                                   3: "Trách nhiệm thi hành"})
    sections[0] += ("\n\nĐối chiếu: Quyết định học phí năm học 2026–2027 (QĐ 12006/QĐ-ĐHBK, Phụ lục II mục I) vẫn quy đổi "
                    "học phần Giáo dục thể chất 1 TCHT = 1,5 TCHP.")
    assert "1 tín chỉ học tập bằng 1,5 tín chỉ học phí" in sections[0] and "học kỳ 2022.3" in sections[1]
    front = {
        "source_id": SID,
        "title": "Quyết định về mức học phí của tất cả các học phần Giáo dục thể chất",
        "doc_type": "quyet_dinh",
        "decision_number": "5902/QĐ-ĐHBK",
        "issued_on": "2023-07-21",
        "effective_from": "học kỳ 2022.3 (Điều 2)",
        "supersedes": [],
        "validity": "chua_xac_nhan_hieu_luc",
        "applies_to": {"level": ["dai_hoc"], "cohorts": None, "programs": "đại học chính quy (Điều 1)"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "ocr_da_soat",
        "scope": "Toàn văn Quyết định 1 trang, Điều 1–3.",
    }
    write_update(SID, "11_hoc_phi", front, sections)
    print(f"{SID}: 3 articles")


if __name__ == "__main__":
    main()
