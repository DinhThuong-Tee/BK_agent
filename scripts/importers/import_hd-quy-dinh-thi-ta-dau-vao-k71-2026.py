"""Import "Quy định đối với thí sinh tham dự kỳ thi tiếng Anh đầu vào" (K71, 2026).

One-page PDF (text layer) on clc.hust.edu.vn (Trung tâm Ngôn ngữ và Hỗ trợ học tập), linked as
"Quy định thi" from CTSV handbook article 129 (Kế hoạch kiểm tra, đánh giá năng lực tiếng Anh đầu
vào của sinh viên K71, created 19/08/2026). Items 1–12 as printed; no number or date on the PDF.
"""

from pathlib import Path
import re
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import load_meta, page_texts, repair_vietnamese, write_update

SID = "hd-quy-dinh-thi-ta-dau-vao-k71-2026"
LABEL = "Quy định đối với thí sinh thi tiếng Anh đầu vào K71"


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 1
        text = page_texts(pdf)[0]
    text, changes = repair_vietnamese(text)
    assert not changes, changes
    assert text.startswith("QUY ĐỊNH ĐỐI VỚI THÍ SINH")
    body = text[text.index("1. Có mặt"):]
    items = re.findall(r"(?m)^(\d+)\. ", body)
    assert items == [str(n) for n in range(1, len(items) + 1)] and len(items) >= 12, items
    assert "Thí sinh đến muộn 15 phút" in body
    sections = [f"## Nội quy phòng thi tiếng Anh đầu vào (máy tính) — {LABEL}\n\n{normalize_pdf_lines(body)}"]
    front = {
        "source_id": SID,
        "title": "Quy định đối với thí sinh tham dự kỳ thi tiếng Anh đầu vào cho sinh viên Đại học Bách khoa Hà Nội",
        "doc_type": "quy_dinh",
        "decision_number": None,
        "issued_on": None,
        "effective_from": None,
        "supersedes": [],
        "validity": "hien_hanh",
        "applies_to": {"level": ["dai_hoc"], "cohorts": "K71 (kỳ thi đầu vào năm 2026)", "programs": None},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": f"Toàn văn {len(items)} điều khoản (1 trang); PDF không ghi số, ngày; file đăng trong thư mục 2026/08 của clc.hust.edu.vn.",
    }
    write_update(SID, "10_tan_sinh_vien", front, sections)
    print(f"{SID}: {len(items)} items")


if __name__ == "__main__":
    main()
