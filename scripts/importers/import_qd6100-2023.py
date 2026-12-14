"""Import QĐ 6100/QĐ-ĐHBK (27/7/2023): Hướng dẫn thủ tục xác nhận văn bằng, chứng chỉ, kết quả học tập.

Scanned PDF (4 pages, page 4 blank) on ctt.hust.edu.vn (bài viết 43400). Number and date are
handwritten (the day "27" is read from handwriting; see notes/can-quyet-dinh.md).
"""

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import decision_sections, load_meta, reviewed_pages, write_update

SID = "qd6100-2023"
LABEL = "Hướng dẫn xác nhận văn bằng, chứng chỉ, kết quả học tập (QĐ 6100/2023)"


def main():
    meta, _ = load_meta(SID)
    pages = reviewed_pages(SID)
    sections = decision_sections(pages[1], LABEL, {1: "Ban hành Hướng dẫn", 2: "Hiệu lực", 3: "Trách nhiệm thi hành"})
    guide = "\n".join(pages[i] for i in (2, 3)).split("Bách khoa Hà Nội)\n", 1)[1]
    parts = re.split(r"(?m)^(I|II|III)\. ([^\n]+)\n", guide)
    assert parts[1::3] == ["I", "II", "III"], parts[1::3]
    for roman, title, body in zip(parts[1::3], parts[2::3], parts[3::3]):
        sections.append(f"## Mục {roman} — {LABEL}: {title.strip()}\n\n{normalize_pdf_lines(body.strip())}")
    body = "\n".join(sections)
    assert "Email: dt@hust.edu.vn" in body and "(+84).243.868.2305" in body
    front = {
        "source_id": SID,
        "title": "Hướng dẫn triển khai thủ tục hành chính về xác nhận văn bằng, chứng chỉ, kết quả học tập",
        "doc_type": "huong_dan",
        "decision_number": "6100/QĐ-ĐHBK",
        "issued_on": "2023-07-27",
        "effective_from": "ngày ký (Quyết định Điều 2)",
        "supersedes": [],
        "validity": "chua_xac_nhan_hieu_luc",
        "applies_to": {"level": ["dai_hoc", "thac_si", "tien_si"], "cohorts": None,
                       "programs": "người học và người đã tốt nghiệp (mục I)"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "ocr_da_soat",
        "scope": "Quyết định Điều 1–3 và Hướng dẫn mục I–III.",
    }
    write_update(SID, "16_ho_so_giay_to", front, sections)
    print(f"{SID}: decision + parts I–III")


if __name__ == "__main__":
    main()
