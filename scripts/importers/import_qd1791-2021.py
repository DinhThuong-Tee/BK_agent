"""Import QĐ 1791/QĐ-ĐHBK-ĐT (06/8/2021): Quy định tổ chức thi theo phương thức trực tuyến.

Scanned PDF (8 pages) on ctt.hust.edu.vn (bài viết 38102; item 5 of the CTSV handbook).
Text from the proofread OCR transcript data/corpus_updates/qd1791-2021/qd1791-2021.ocr.txt.
"""

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import article_sections, decision_sections, load_meta, reviewed_pages, write_update

SID = "qd1791-2021"
LABEL = "Quy định tổ chức thi trực tuyến (QĐ 1791/2021)"


def main():
    meta, _ = load_meta(SID)
    pages = reviewed_pages(SID)
    assert sorted(pages) == list(range(1, 9))
    sections = decision_sections(pages[1], LABEL, {1: "Ban hành Quy định", 2: "Hiệu lực và trách nhiệm thi hành"})
    regulation = "\n".join(pages[i] for i in range(2, 6)).split("Bách khoa Hà Nội)\n", 1)[1]
    sections += [s for _, s in article_sections(regulation, LABEL, 9)]
    appendix = "\n".join(pages[i] for i in (6, 7, 8)).split("\n", 1)[1]
    parts = re.split(r"(?m)^([ABCD])\. ([^\n]+)\n", appendix)
    assert parts[1::3] == ["A", "B", "C", "D"], parts[1::3]
    for letter, title, body in zip(parts[1::3], parts[2::3], parts[3::3]):
        sections.append(f"## Phụ lục mục {letter} — {LABEL}: {title}\n\n"
                        f"Phụ lục \"Quy trình tổ chức thi trực tuyến\" (Điều 8 khoản 1).\n\n{normalize_pdf_lines(body.strip())}")
    body = "\n".join(sections)
    for needle in ("tối đa là 10 phút sau hết giờ làm bài thi", "tối thiểu 30 đề/học phần", "60 phút đến 120 phút",
                   "40 phút đến 70 phút", "tối đa 49 sinh viên/phòng thi", "tối đa 40 thí sinh/phòng thi",
                   "tối thiểu là 1 năm kể từ ngày công bố kết quả thi"):
        assert needle in body, needle
    front = {
        "source_id": SID,
        "title": "Quy định tổ chức thi theo phương thức trực tuyến",
        "doc_type": "quy_dinh",
        "decision_number": "1791/QĐ-ĐHBK-ĐT",
        "issued_on": "2021-08-06",
        "effective_from": "ngày ký (Quyết định Điều 2, Quy định Điều 9)",
        "supersedes": [],
        "validity": "hien_hanh",  # user decision 14/11/2026 (notes/can-quyet-dinh.md mục 2–3)
        "applies_to": {"level": ["dai_hoc", "thac_si", "tien_si"], "cohorts": None,
                       "programs": "theo Điều 1, 9"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "ocr_da_soat",
        "scope": "Quyết định Điều 1–2, Quy định Điều 1–9 và Phụ lục quy trình thi A–D.",
    }
    write_update(SID, "03_diem_va_danh_gia", front, sections)
    print(f"{SID}: 9 articles, appendix A–D")


if __name__ == "__main__":
    main()
