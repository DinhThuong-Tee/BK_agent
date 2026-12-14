"""Import QĐ 5980/QĐ-ĐHBK (24/7/2023): Hướng dẫn triển khai công tác thực tập tại các cơ sở ngoài Đại học.

Scanned PDF (4 pages) on ctt.hust.edu.vn (bài viết 43399). Number and date are handwritten
(read from the page-1 image; the number matches the file name QD5980DT2023.pdf).
The guide is organised in Roman-numbered parts, not Điều; the original numbers two parts
"II." and two items "2." in part III — kept verbatim.
"""

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import decision_sections, load_meta, reviewed_pages, write_update

SID = "qd5980-2023"
LABEL = "Hướng dẫn thực tập tại cơ sở ngoài Đại học (QĐ 5980/2023)"


def main():
    meta, _ = load_meta(SID)
    pages = reviewed_pages(SID)
    sections = decision_sections(pages[1], LABEL, {1: "Ban hành Hướng dẫn", 2: "Hiệu lực", 3: "Trách nhiệm thi hành"})
    guide = "\n".join(pages[i] for i in (2, 3, 4)).split("Bách khoa Hà Nội)\n", 1)[1]
    parts = re.split(r"(?m)^(I|II|III|IV)\. ([^\n]+)\n", guide)
    assert parts[1::3] == ["I", "II", "II", "III", "IV"], parts[1::3]
    for roman, title, body in zip(parts[1::3], parts[2::3], parts[3::3]):
        sections.append(f"## Mục {roman} — {LABEL}: {title.strip()}\n\n{normalize_pdf_lines(body.strip())}")
    body = "\n".join(sections)
    for needle in ("ít nhất 01 giảng viên hướng dẫn thực tập", "hệ thống eHUST", "phải tham gia thi kết thúc học phần tại Đại học Bách khoa Hà Nội"):
        assert needle in body, needle
    front = {
        "source_id": SID,
        "title": "Hướng dẫn triển khai công tác thực tập tại các cơ sở ngoài Đại học",
        "doc_type": "huong_dan",
        "decision_number": "5980/QĐ-ĐHBK",
        "issued_on": "2023-07-24",
        "effective_from": "ngày ký (Quyết định Điều 2)",
        "supersedes": [],
        "validity": "chua_xac_nhan_hieu_luc",
        "applies_to": {"level": ["dai_hoc", "thac_si"], "cohorts": None, "programs": "học phần thực tập tại cơ sở ngoài ĐHBK"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "ocr_da_soat",
        "scope": "Quyết định Điều 1–3 và Hướng dẫn mục I–IV (4 trang).",
    }
    write_update(SID, "24_thuc_tap", front, sections)
    print(f"{SID}: decision + parts I–IV")


if __name__ == "__main__":
    main()
