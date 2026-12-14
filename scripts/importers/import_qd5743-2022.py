"""Import QĐ 5743/QĐ-ĐHBK (21/12/2022): bổ sung chứng chỉ VSTEP vào bảng quy đổi chứng chỉ tiếng Anh.

PDF (2 pages, text layer, digitally signed 21/12/2022) on ctt.hust.edu.vn, linked from bài viết
40291. Page 1 leaves the number and day blank ("Số: /QĐ-ĐHBK … ngày tháng 12 năm 2022"); the
appendix caption on page 2 prints "Quyết định số 5743/QĐ-ĐHBK ngày 21/12/2022".

Điều 1 adds VSTEP to Phụ lục 2 of QĐ 119/QĐ-ĐHBK-ĐT (the K65 foreign-language regulation).
Like the QĐ 119 appendices (notes/can-quyet-dinh.md mục 13), the replacement table goes to
data/corpus_review (pass --index to index it); the decision itself and the linking page's
APTIS notice are indexed.
"""

from pathlib import Path
import re
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import page_lines
from scripts.importers._vn_pdf import decision_sections, load_meta, md_table, page_texts, repair_vietnamese, write_update

SID = "qd5743-2022"
LABEL = "Bổ sung VSTEP vào bảng quy đổi chứng chỉ tiếng Anh (QĐ 5743/2022)"
APTIS = "Tạm thời trường không tiếp nhận Chứng chỉ APTIS có ngày thi sau 15/1/2023."


def linking_page_lines():
    """Text of the linking page bài viết 40291 (saved by fetch_hust_sources.py as linked_from.html)."""
    from bs4 import BeautifulSoup
    html = (Path(__file__).resolve().parents[2] / "data/corpus_sources" / SID / "linked_from.html").read_text(encoding="utf-8")
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    text = soup.select_one(".col-md-9").get_text("\n")
    return [" ".join(l.split()) for l in text.splitlines() if l.strip()]


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 2
        texts = page_texts(pdf)
        rows = pdf.pages[1].find_tables()[0].extract()
    head, changes = repair_vietnamese(texts[0])
    assert not changes, changes
    assert "Kèm theo Quyết định số 5743/QĐ-ĐHBK ngày 21/12/2022" in texts[1]
    sections = decision_sections(head, LABEL, {1: "Bổ sung chứng chỉ VSTEP vào Phụ lục 2 của QĐ 119/2021",
                                               2: "Hiệu lực từ học kỳ 1 năm học 2022-2023", 3: "Trách nhiệm thi hành"},
                                 "Số và ngày quyết định để trống ở trang 1; lấy theo dòng \"Kèm theo Quyết định số 5743/QĐ-ĐHBK "
                                 "ngày 21/12/2022\" in ở phụ lục (trang 2).")
    page = linking_page_lines()
    assert APTIS in page, page
    sections.append(f"## Không tiếp nhận chứng chỉ APTIS thi sau 15/1/2023 — {LABEL}\n\n"
                    f"Trang dẫn tới quyết định (ctt.hust.edu.vn, bài viết 40291, \"Quy định bổ sung danh mục quy đổi tương "
                    f"đương các chứng chỉ tiếng Anh\") ghi:\n\n{APTIS}\n\n"
                    "Ghi chú biên tập: câu này nằm trên trang dẫn, không nằm trong PDF quyết định; trang không ghi ngày đăng.")
    assert "học kỳ 1 năm học 2022-2023" in sections[1]
    cells = [[" ".join(c.split()).replace("“", "\"").replace("”", "\"") for c in r] for r in rows]
    cells = [[c.replace("\"", "“", 1).replace("\"", "”", 1) if c.count("\"") == 2 else c for c in r] for r in cells]
    headers, body = cells[0], cells[1:]
    assert len(body) == 8 and body[0][0] == "≤ 345" and body[-1][3] == "≥ 6"
    for r in body:
        r[4] = r[4].replace(" PET", "; PET").replace(" FCE", "; FCE").replace(" CAE", "; CAE")
    appendix = (f"## Phụ lục 2 (sửa đổi) — {LABEL}: Danh mục quy đổi tương đương các chứng chỉ tiếng Anh\n\n"
                "Phụ lục 2 kèm theo Quyết định số 5743/QĐ-ĐHBK ngày 21/12/2022, thay bảng tại Phụ lục 2 của QĐ 119/QĐ-ĐHBK-ĐT "
                "(quy định ngoại ngữ từ K65).\n\n" + md_table(headers, body) +
                "\n\nGhi chú: Các trường hợp quy đổi tương đương khác do Hiệu trưởng quyết định.\n\n"
                "Ghi chú biên tập: trong ô nhiều dòng của cột Cambridge English Tests, dấu \";\" thay cho xuống dòng. "
                "Tiêu đề \"TOEF iBT\" và hai dòng Cambridge Scale \"140 ÷ 145\", \"145 ÷ 150\" (cùng chứa 145) giữ đúng như bản gốc.\n\n"
                "Nguồn bảng: trang PDF 2 (lớp chữ, đã so ảnh trang).")
    front = {
        "source_id": SID,
        "title": "Quyết định bổ sung danh mục quy đổi tương đương các chứng chỉ tiếng Anh",
        "doc_type": "quyet_dinh",
        "decision_number": "5743/QĐ-ĐHBK",
        "issued_on": "2022-12-21",
        "effective_from": "học kỳ 1 năm học 2022-2023 (Điều 2)",
        "supersedes": [],
        "validity": "khoa_cu",
        "applies_to": {"level": ["dai_hoc"], "cohorts": "K65–K67 (bổ sung Phụ lục 2 của QĐ 119/2021)",
                       "programs": "đại học chính quy"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": "Quyết định Điều 1–3 và thông báo APTIS trên trang dẫn; bảng Phụ lục 2 để ở data/corpus_review (không index).",
    }
    write_update(SID, "09_ngoai_ngu", front, sections)
    folder = "data/corpus_updates" if "--index" in sys.argv else "data/corpus_review"
    if folder == "data/corpus_review":
        write_update(SID, "09_ngoai_ngu", {**front, "scope": "Bảng Phụ lục 2 (8 dòng)."}, [appendix], folder)
    else:
        write_update(SID, "09_ngoai_ngu", front, sections + [appendix])
    print(f"{SID}: {len(sections)} sections indexed, appendix -> {folder}")


if __name__ == "__main__":
    main()
