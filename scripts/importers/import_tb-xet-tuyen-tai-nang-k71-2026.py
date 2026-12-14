"""Import Thông báo xét tuyển sinh viên vào các chương trình đào tạo tài năng tích hợp Cử nhân – Thạc sĩ khóa 71.

PDF (4 pages, text layer) on ctt.hust.edu.vn, linked from CTSV handbook article 139. Dated
15/08/2026 ("Số: /TB-ĐHBK", number blank). Sections 1–8 as numbered; tables from the PDF grid
(scripts/importers/_pdf_tables.py). Mục 3 states the NĐ 179/2026/NĐ-CP scholarship amounts for
talent programmes.
"""

from pathlib import Path
import re
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._pdf_tables import fill, text_with_placeholders
from scripts.importers._vn_pdf import load_meta, repair_vietnamese, write_update

SID = "tb-xet-tuyen-tai-nang-k71-2026"
LABEL = "Thông báo xét tuyển chương trình tài năng K71 (15/08/2026)"
TITLES = ["Giới thiệu chung", "Thông tin chương trình", "Chính sách học bổng", "Danh mục chương trình và chỉ tiêu",
          "Đối tượng và điều kiện đăng ký", "Yêu cầu về năng lực học tập trong quá trình đào tạo",
          "Kế hoạch triển khai", "Liên hệ tư vấn"]


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 4
        text, tables = text_with_placeholders(pdf)
    text, changes = repair_vietnamese(text)
    assert not changes, changes
    assert "Hà Nội, ngày 15 tháng 08 năm 2026" in text
    heads = [re.search(rf"(?m)^{n}\. {re.escape(t)}$", text) for n, t in enumerate(TITLES, 1)]
    assert all(heads), [t for t, h in zip(TITLES, heads) if not h]
    sections = []
    for i, h in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        chunks = re.split(r"(\n@@TABLE\d+@@\n)", text[h.end():end])
        body = "".join(c if c.startswith("\n@@TABLE") else normalize_pdf_lines(c.strip()) + "\n" for c in chunks if c.strip())
        sections.append(f"## Mục {i + 1} — {LABEL}: {TITLES[i]}\n\n{fill(body, tables)}")
    joined = "\n".join(sections)
    assert "@@TABLE" not in joined
    for needle in ("5.500.000 đồng/tháng", "7.400.000 đồng/tháng", "180 tín chỉ", "| 9 | 05/9/2026 |", "bậc 4/6"):
        assert needle in joined, needle
    front = {
        "source_id": SID,
        "title": "Thông báo xét tuyển sinh viên vào các chương trình đào tạo tài năng tích hợp Cử nhân – Thạc sĩ khóa 71",
        "doc_type": "thong_bao",
        "decision_number": None,
        "issued_on": "2026-08-15",
        "effective_from": None,
        "supersedes": [],
        "validity": "hien_hanh",
        "applies_to": {"level": ["dai_hoc"], "cohorts": "K71", "programs": "7 CTĐT tài năng (mục 4)"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": "Toàn văn mục 1–8 kèm các bảng; số thông báo để trống.",
    }
    write_update(SID, "08_tai_nang_k71", front, sections)
    print(f"{SID}: {len(sections)} sections, {len(tables)} tables")


if __name__ == "__main__":
    main()
