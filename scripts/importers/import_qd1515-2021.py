"""Import QĐ 1515/QĐ-ĐHBK-ĐT (29/6/2021): dạy-học trên nền tảng công nghệ kết nối và trực tuyến.

Scanned PDF (7 pages) on ctt.hust.edu.vn (bài viết 38103; item 4 of the CTSV handbook).
Text from the proofread OCR transcript data/corpus_updates/qd1515-2021/qd1515-2021.ocr.txt.
"""

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import article_sections, decision_sections, load_meta, reviewed_pages, write_update

SID = "qd1515-2021"
LABEL = "Quy định dạy-học trực tuyến và B-Learning (QĐ 1515/2021)"


def main():
    meta, _ = load_meta(SID)
    pages = reviewed_pages(SID)
    assert sorted(pages) == list(range(1, 8))
    sections = decision_sections(pages[1], LABEL, {1: "Ban hành Quy định", 2: "Hiệu lực và trách nhiệm thi hành"})
    regulation = "\n".join(pages[i] for i in range(2, 6)).split("Bách khoa Hà Nội)\n", 1)[1]
    sections += [s for _, s in article_sections(regulation, LABEL, 9)]
    appendix = "\n".join(pages[i] for i in (6, 7)).split("Bách khoa Hà Nội)\n", 1)[1]
    parts = re.split(r"(?m)^Phụ lục (\d)[:.] ([^\n]+(?:\n(?!\d\. )[^\n]+)?)\n", appendix)
    assert parts[1::3] == ["1", "2", "3"], parts[1::3]
    for number, title, body in zip(parts[1::3], parts[2::3], parts[3::3]):
        sections.append(f"## Phụ lục {number} — {LABEL}: {' '.join(title.split())}\n\n{normalize_pdf_lines(body.strip())}")
    body = "\n".join(sections)
    for needle in ("không vượt quá 30% tổng số tín chỉ", "tối đa là 70% thời lượng", "trọng số tối thiểu là 0,3",
                   "từ 40 người học trở lên", "Dung lượng tối đa 400 MB", "học kỳ 2 năm học 2020-2021", "điểm c khoản 2"):
        assert needle in body, needle
    front = {
        "source_id": SID,
        "title": "Quy định dạy-học trực tuyến",
        "doc_type": "quy_dinh",
        "decision_number": "1515/QĐ-ĐHBK-ĐT",
        "issued_on": "2021-06-29",
        "effective_from": "HK2 năm học 2020-2021 (Điều 9)",
        "supersedes": ["Các quy định trước đây trái với Quy định này (Điều 9)"],
        "validity": "hien_hanh",  # user decision 14/11/2026 (notes/can-quyet-dinh.md mục 2–3)
        "applies_to": {"level": ["dai_hoc", "thac_si", "tien_si"], "cohorts": None,
                       "programs": "theo Điều 1"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "ocr_da_soat",
        "scope": "Quyết định Điều 1–2, Quy định Điều 1–9, Phụ lục 1–3 (yêu cầu bài giảng B-Learning, quy trình thẩm định, triển khai).",
    }
    write_update(SID, "03_diem_va_danh_gia", front, sections)
    print(f"{SID}: 9 articles, Phụ lục 1–3")


if __name__ == "__main__":
    main()
