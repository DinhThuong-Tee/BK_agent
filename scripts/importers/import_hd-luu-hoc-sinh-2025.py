"""Import Quy định quản lý và hỗ trợ lưu học sinh (2025).

Source: signed PDF (9 pages) on Google Drive, linked from item 11 ("Bản tiếng Việt")
of https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung.
Decision number/date blank; page-1 signatures dated 07/10/2025. The Phụ lục is a
blank personal-information form; only its numbered field labels are indexed.
"""

from pathlib import Path
import re
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._vn_pdf import (article_sections, decision_sections, load_meta, page_texts,
                                       repair_vietnamese, write_update)

SID = "hd-luu-hoc-sinh-2025"
LABEL = "Quy định quản lý và hỗ trợ lưu học sinh 2025"


def form_fields(pdf):
    fields = []
    for index in (7, 8):
        for row in pdf.pages[index].extract_tables()[0]:
            if row[0] and row[0].isdigit():
                label = row[1] if row[0] != "1" else "Họ/Family name; Tên đệm/Middle name; Tên/First name"
                label = re.sub(r"\s*\n\s*", " ", label.split("\n. .")[0].split("\nTừ/From")[0].split("\n□")[0])
                label = re.sub(r"[ .]{3,}.*", "", label).strip()
                fields.append(f"{row[0]}. {label}")
    assert [int(f.split(".")[0]) for f in fields] == list(range(1, 17)), fields
    return fields


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 9
        texts = page_texts(pdf)
        fields = form_fields(pdf)
    text, changes = repair_vietnamese("\n".join(texts[:7]))
    assert not changes, changes
    head, regulation = text.split("của Giám đốc Đại học Bách khoa Hà Nội)", 1)
    sections = decision_sections(
        head, LABEL, {1: "Ban hành Quy định", 2: "Hiệu lực và văn bản bị thay thế", 3: "Trách nhiệm thi hành"},
        "Bản PDF công bố để trống số và ngày quyết định; các chữ ký số trên trang 1 ghi ngày 07/10/2025.")
    sections += [s for _, s in article_sections(regulation, LABEL, 15)]
    sections.append(f"## Phụ lục — {LABEL}: Mẫu lý lịch lưu học sinh (Information form for international students)\n\n"
                    "Mẫu song ngữ kèm theo Quy định, dán ảnh 4x4, viết họ tên bằng chữ in hoa. Các mục cần khai:\n\n"
                    + "\n".join(fields))
    front = {
        "source_id": SID,
        "title": "Quy định quản lý và hỗ trợ lưu học sinh tại Đại học Bách khoa Hà Nội",
        "doc_type": "quy_dinh",
        "decision_number": None,
        "issued_on": "2025-10-07",
        "effective_from": "ngày ký (Quyết định Điều 2)",
        "supersedes": ["Quy định quản lý, hỗ trợ sinh viên nước ngoài học tập ban hành theo QĐ 5777/QĐ-ĐHBK ngày 18/7/2023 (Quyết định Điều 2)"],
        "validity": "hien_hanh",
        "applies_to": {"level": ["dai_hoc", "thac_si", "tien_si"], "cohorts": "lưu học sinh đang học",
                       "programs": "theo Điều 1 của Quy định"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": "Quyết định Điều 1–3, Quy định Chương I–IV Điều 1–15; Phụ lục mẫu lý lịch chỉ ghi các mục.",
    }
    write_update(SID, "26_trao_doi_quoc_te", front, sections)
    print(f"{SID}: 15 articles, form with {len(fields)} fields")


if __name__ == "__main__":
    main()
