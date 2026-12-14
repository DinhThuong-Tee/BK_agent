"""Import "Hướng dẫn học tập chương trình đào tạo kỹ sư chuyên sâu đặc thù (180 TC)".

PDF (2 pages, text layer) on ctt.hust.edu.vn, linked from bài viết 41372, which the CTSV
handbook (mục 3, "Hướng dẫn học chuyển tiếp chương trình kỹ sư chuyên sâu đặc thù (180 TC)")
links to. The PDF has no number, date or signature; its metadata creation date is
11/09/2023 (not used as issue date). Same convention as the undated CTT pages: validity
chua_xac_nhan_hieu_luc, year 2026 in the source_id = year retrieved. Sections 1–7 as numbered.
"""

from pathlib import Path
import re
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import load_meta, page_texts, repair_vietnamese, write_update

SID = "hd-hoc-kscs-180tc-bv41372-2026"
LABEL = "Hướng dẫn học KSCS đặc thù 180 TC (CTT bài viết 41372)"


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 2
        text = "\n".join(page_texts(pdf))
    text, changes = repair_vietnamese(text)
    assert not changes, changes
    text = re.sub(r"(?m)^(\d)\.\n", r"\1. ", text)  # "3." alone on a line, title on the next
    heads = list(re.finditer(r"(?m)^(\d)\. ([^\n:]+)(:?)", text))
    assert [h[1] for h in heads] == [str(n) for n in range(1, 8)], [h[0] for h in heads]
    sections = []
    for i, h in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        body = text[h.end():end].strip()
        title = h[2].strip()
        sections.append(f"## Mục {h[1]} — {LABEL}: {title}\n\n{normalize_pdf_lines(body)}")
    joined = " ".join("\n".join(sections).split())
    for needle in ("tích lũy từ 118 tín chỉ trở lên", "tối đa 15 tín chỉ của CTĐT KS", "Bậc 7 theo Khung trình độ quốc gia",
                   "Học bổng khuyến khích học tập không áp dụng", "Mức thu tương đương học phí bậc đại học (Cử nhân)"):
        assert needle in joined, needle
    front = {
        "source_id": SID,
        "title": "Hướng dẫn học tập chương trình đào tạo kỹ sư chuyên sâu đặc thù (180 TC)",
        "doc_type": "huong_dan",
        "decision_number": None,
        "issued_on": None,
        "effective_from": None,
        "supersedes": [],
        "validity": "chua_xac_nhan_hieu_luc",
        "applies_to": {"level": ["dai_hoc", "kscs"], "cohorts": "từ K62 (mục 1)",
                       "programs": "CTĐT có bậc kỹ sư chuyên sâu đặc thù"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": "Toàn văn mục 1–7. PDF không ghi số, ngày; năm 2026 trong source_id là năm truy cập.",
    }
    write_update(SID, "07_chuong_trinh", front, sections)
    print(f"{SID}: {len(sections)} sections")


if __name__ == "__main__":
    main()
