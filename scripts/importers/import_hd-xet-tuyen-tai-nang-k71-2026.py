"""Import Quy định xét tuyển vào các chương trình đào tạo tài năng tích hợp Cử nhân – Thạc sĩ khóa 71.

PDF (5 pages, text layer, no number/signature) attached to the 15/08/2026 notice
(tb-xet-tuyen-tai-nang-k71-2026), both linked from CTSV handbook article 139. Điều 1–7; tables
come from the PDF table grid with merged cells resolved (scripts/importers/_pdf_tables.py).
The original cross-references "Điều 4 và Điều 6" (method is Điều 5) and "chế tài quy định tại
Điều 7" (withdrawal is Điều 6) are kept as printed.
"""

from pathlib import Path
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._pdf_tables import fill, text_with_placeholders
from scripts.importers._vn_pdf import article_sections, load_meta, repair_vietnamese, write_update

SID = "hd-xet-tuyen-tai-nang-k71-2026"
LABEL = "Quy định xét tuyển chương trình tài năng K71 (2026)"
NOTE = ("Ghi chú biên tập: văn bản gốc viện dẫn \"Điều 4 và Điều 6\" (phương thức tuyển chọn ở Điều 5) và "
        "\"chế tài quy định tại Điều 7\" (rút khỏi danh sách trúng tuyển ở Điều 6); giữ nguyên như bản gốc.")


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 5
        text, tables = text_with_placeholders(pdf)
    text, changes = repair_vietnamese(text)
    assert not changes, changes
    body = text[text.index("Điều 1. "):]
    sections = []
    for number, section in article_sections(body, LABEL, 7):
        section = fill(section, tables)
        if number in (3, 5):
            section += "\n\n" + NOTE
        sections.append(section)
    joined = "\n".join(sections)
    assert "@@TABLE" not in joined
    for needle in ("| IT-TN | Khoa học máy tính", "| EM-TN | Logistics và Quản lý chuỗi cung ứng | Trường Kinh tế | 30 |",
                   "không quá 1,5 lần chỉ tiêu", "trong vòng 01 tuần", "Toán → Hóa học → Sinh học"):
        assert needle in joined, needle
    front = {
        "source_id": SID,
        "title": "Quy định xét tuyển vào các chương trình đào tạo tài năng tích hợp Cử nhân – Thạc sĩ khóa 71",
        "doc_type": "quy_dinh",
        "decision_number": None,
        "issued_on": "2026-08-15",
        "effective_from": None,
        "supersedes": [],
        "validity": "hien_hanh",
        "applies_to": {"level": ["dai_hoc"], "cohorts": "K71", "programs": "7 CTĐT tài năng (Điều 2)"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": "Toàn văn Điều 1–7 kèm các bảng. Ngày 15/08/2026 lấy theo thông báo kèm theo và tên file.",
    }
    write_update(SID, "08_tai_nang_k71", front, sections)
    print(f"{SID}: {len(sections)} articles, {len(tables)} tables")


if __name__ == "__main__":
    main()
