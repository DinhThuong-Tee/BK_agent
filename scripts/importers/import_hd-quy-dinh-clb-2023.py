"""Import Quy định hỗ trợ, quản lý hoạt động các Câu lạc bộ sinh viên (2023).

PDF (10 pages, text layer) on Google Drive, linked from CTSV handbook article 107 ("Hướng dẫn
triển khai các vấn đề liên quan đến CLB Sinh viên"). Number and date are blank; page-1 digital
signatures are dated 25–26/07/2023, issued_on = last signature date (convention, decision 8).
Sections: decision Điều 1–3, regulation Điều 1–17 (Chương I–VI), Mẫu 01 (đề án thành lập CLB)
and Mẫu 02 (khung quy chế hoạt động CLB) as one section each. Printed page numbers that the text
layer leaves mid-page (a line holding only "2".."7") are dropped.
"""

from pathlib import Path
import re
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import (article_sections, decision_sections, load_meta, page_texts,
                                       repair_vietnamese, write_update)

SID = "hd-quy-dinh-clb-2023"
LABEL = "Quy định hỗ trợ, quản lý CLB sinh viên (2023)"


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 10
        text = "\n".join(page_texts(pdf))
    text, changes = repair_vietnamese(text)
    assert not changes, changes
    text = re.sub(r"(?m)^\d{1,2}\n", "", text)  # stray printed page numbers
    head, rest = text.split("QUY ĐỊNH\nHỖ TRỢ, QUẢN LÝ HOẠT ĐỘNG CÁC CÂU LẠC BỘ SINH VIÊN", 1)
    head = head.rsplit("BỘ GIÁO DỤC VÀ ĐÀO TẠO", 1)[0]
    regulation, templates = rest.split("\nMẫu 01\n", 1)
    form1, form2 = templates.split("\nMẫu 02\n", 1)
    sections = decision_sections(head, LABEL, {1: "Ban hành Quy định", 2: "Hiệu lực", 3: "Trách nhiệm thi hành"},
                                 "Bản PDF để trống số và ngày quyết định; các chữ ký số trên trang 1 ghi ngày 25–26/07/2023.")
    sections += [s for _, s in article_sections(regulation[regulation.index("Chương I\n"):], LABEL, 17)]
    sections.append(f"## Mẫu 01 — {LABEL}: Đề án thành lập CLB\n\n{normalize_pdf_lines(form1.strip())}")
    sections.append(f"## Mẫu 02 — {LABEL}: Khung quy chế hoạt động CLB\n\n{normalize_pdf_lines(form2.strip())}")
    joined = " ".join("\n".join(sections).split())
    for needle in ("Điều 4 — Quy định hỗ trợ", "Hội phí", "Phòng/Ban chức năng CTSV phối hợp", "Thành lập CLB"):
        assert needle in joined, needle
    front = {
        "source_id": SID,
        "title": "Quy định hỗ trợ, quản lý hoạt động các Câu lạc bộ sinh viên",
        "doc_type": "quy_dinh",
        "decision_number": None,
        "issued_on": "2023-07-26",
        "effective_from": "ngày ký (Điều 2)",
        "supersedes": [],
        "validity": "chua_xac_nhan_hieu_luc",
        "applies_to": {"level": ["dai_hoc"], "cohorts": None, "programs": "CLB sinh viên thuộc ĐHBK Hà Nội"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": "Quyết định Điều 1–3, Quy định Điều 1–17, Mẫu 01 và Mẫu 02 (10 trang).",
    }
    write_update(SID, "28_hoat_dong", front, sections)
    print(f"{SID}: {len(sections)} sections")


if __name__ == "__main__":
    main()
