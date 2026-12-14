"""Import Quy định xét cấp học bổng khuyến khích học tập (KKHT), 2023.

Source: signed PDF (3 pages) on HUST's OneDrive (husteduvn-my.sharepoint.com),
linked from item 8 of https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung.
Decision number and date are blank; page-1 signatures are dated 17–18/07/2023.
Điều 7: effective from the HK1 2023-2024 scholarship round. No newer KKHT
regulation was found on HUST pages, but its validity for 2026-2027 is not
confirmed; the user decided (14/11/2026) to treat it as hien_hanh because the CTSV handbook still links it.
"""

from pathlib import Path
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._vn_pdf import (article_sections, decision_sections, load_meta, page_texts,
                                       repair_vietnamese, write_update)

SID = "hd-hoc-bong-kkht-2023"
LABEL = "Quy định học bổng khuyến khích học tập 2023"


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 3
        raw = "\n".join(page_texts(pdf))
    text, changes = repair_vietnamese(raw)
    assert not changes, changes
    head, regulation = text.split("của Giám đốc Đại học Bách khoa Hà Nội)", 1)
    sections = decision_sections(head, LABEL, {1: "Ban hành Quy định xét cấp học bổng KKHT",
                                               2: "Hiệu lực và trách nhiệm thi hành"},
                                 "Bản PDF công bố để trống số và ngày quyết định; các chữ ký số trên trang 1 ghi ngày 17–18/07/2023.")
    articles = article_sections(regulation, LABEL, 7)
    sections += [s for _, s in articles]
    body = "\n".join(sections)
    for needle in ("GPA ≥ 3,6 và điểm rèn luyện học kỳ ≥ 90 điểm", "bằng 8% (tám phần\ntrăm)".replace("\n", " "),
                   "Đăng ký học ít hơn 15 tín chỉ", "chậm nhất vào tuần học thứ 10"):
        assert needle in body, needle
    front = {
        "source_id": SID,
        "title": "Quy định xét cấp học bổng khuyến khích học tập tại Đại học Bách khoa Hà Nội",
        "doc_type": "quy_dinh",
        "decision_number": None,
        "issued_on": "2023-07-18",
        "effective_from": "đợt xét, cấp học bổng HK1 năm học 2023-2024 (Điều 7)",
        "supersedes": ["Các quy định trước đây trái với Quy định này (Điều 7), trong đó có Quy định HB KKHT năm 2022"],
        "validity": "hien_hanh",  # user decision 14/11/2026 (notes/can-quyet-dinh.md mục 2–3)
        "applies_to": {"level": ["dai_hoc"], "cohorts": "tất cả các khóa đang học",
                       "programs": "đại học chính quy văn bằng thứ nhất (Điều 1 khoản 2)"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": "Toàn văn 3 trang: Quyết định Điều 1–2 và Quy định Điều 1–7.",
    }
    write_update(SID, "12_hoc_bong", front, sections)
    print(f"{SID}: 7 articles")


if __name__ == "__main__":
    main()
