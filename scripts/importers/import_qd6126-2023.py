"""Import QĐ 6126/QĐ-ĐHBK (28/7/2023): Hướng dẫn triển khai chính sách hỗ trợ sinh viên khuyết tật.

Scanned PDF (5 pages) on HUST's OneDrive, linked from the CTSV handbook item 16. The number
and the day/month are handwritten (raw OCR misread the number as "626"); text comes from the
proofread transcript data/corpus_updates/qd6126-2023/qd6126-2023.ocr.txt (all 5 pages compared
with the page images). Sections: decision Điều 1–3, guidance mục 1, 2.1–2.3, 3.1–3.9.
"""

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import decision_sections, load_meta, reviewed_pages, write_update

SID = "qd6126-2023"
LABEL = "Hỗ trợ sinh viên khuyết tật (QĐ 6126/2023)"


def main():
    meta, _ = load_meta(SID)
    pages = reviewed_pages(SID)
    assert sorted(pages) == [1, 2, 3, 4, 5]
    sections = decision_sections(pages[1] + "\n" + pages[2], LABEL,
                                 {1: "Ban hành Hướng dẫn", 2: "Giao nhiệm vụ triển khai", 3: "Hiệu lực và trách nhiệm thi hành"},
                                 "Số 6126 và ngày 28, tháng 7 viết tay trên bản scan (đọc từ ảnh trang 1 và trang 3).")
    guide = "\n".join(pages[i] for i in (3, 4, 5))
    intro = guide.split("Nhằm hỗ trợ tối đa", 1)[1].split("\n1. ĐỐI TƯỢNG ÁP DỤNG", 1)[0]
    heads = list(re.finditer(r"(?m)^(\d(?:\.\d)?)\. (.+)$", guide))
    numbers = [h[1] for h in heads]
    assert numbers == ["1", "2", "2.1", "2.2", "2.3", "3"] + [f"3.{n}" for n in range(1, 10)], numbers
    parents = {}
    for i, h in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(guide)
        body = guide[h.end():end].strip()
        title = h[2].strip()
        if "." not in h[1]:
            parents[h[1]] = title[:1] + title[1:].lower()
        if not body:
            continue  # "2." and "3." only head their sub-items
        prefix = f"Thuộc mục {h[1][0]}: {parents[h[1][0]]}.\n\n" if "." in h[1] else ""
        if h[1] == "1":
            prefix = "Nhằm hỗ trợ tối đa " + normalize_pdf_lines(intro.strip()) + "\n\n"
        sections.append(f"## Mục {h[1]} — {LABEL}: {title[:1] + title[1:].lower() if title.isupper() else title}\n\n"
                        f"{prefix}{normalize_pdf_lines(body)}")
    joined = "\n".join(sections)
    for needle in ("được miễn học phí theo quy định hiện hành", "80% mức lương cơ sở và hưởng 12 tháng/năm học",
                   "mức 1 triệu đồng/năm học", "(sau 1 tháng)", "Trung tâm Y tế Bách khoa", "hòa nhập vào cộng đồng chung"):
        assert needle in joined, needle
    front = {
        "source_id": SID,
        "title": "Hướng dẫn hỗ trợ sinh viên khuyết tật",
        "doc_type": "huong_dan",
        "decision_number": "6126/QĐ-ĐHBK",
        "issued_on": "2023-07-28",
        "effective_from": "2023-07-28 (Điều 3)",
        "supersedes": [],
        "validity": "chua_xac_nhan_hieu_luc",
        "applies_to": {"level": ["dai_hoc"], "cohorts": None,
                       "programs": "hệ chính quy (mục 1)"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "ocr_da_soat",
        "scope": "Toàn văn Quyết định Điều 1–3 và Hướng dẫn mục 1–3 (5 trang scan, đã soát theo ảnh).",
    }
    write_update(SID, "01_quy_che", front, sections)
    print(f"{SID}: {len(sections)} sections")


if __name__ == "__main__":
    main()
