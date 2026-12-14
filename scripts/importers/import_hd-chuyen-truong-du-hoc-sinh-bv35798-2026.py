"""Import ctt.hust.edu.vn bài viết 35798: Hướng dẫn thủ tục chuyển trường dành cho du học sinh và
sinh viên quốc tế (undated page).

The page links a PDF ("Tải file hướng dẫn tại đây") whose text is the same as the page; the PDF
metadata gives creation date 2021-05-04 (see verify.md). The page text is imported.
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import UNDATED, check_numbers, cut, front, join_bare_links, load, section, tidy
from scripts.importers._vn_pdf import write_update

SID = "hd-chuyen-truong-du-hoc-sinh-bv35798-2026"
LABEL = "Chuyển trường cho du học sinh, sinh viên quốc tế (CTT bài viết 35798)"


def main():
    meta, lines = load(SID)
    body = join_bare_links(tidy(cut(lines, "1. Phạm vi áp dụng", "Tiêu đề email ghi theo cú pháp")))
    assert any(line.endswith("Phòng Đào tạo: dt@hust.edu.vn") for line in body), body
    note = (UNDATED + "; file PDF hướng dẫn liên kết từ trang có nội dung trùng với trang. "
            "Trang ghi địa điểm \"Phòng Đào tạo 202A-C1\".")
    sections = [section("Thủ tục chuyển từ trường đại học nước ngoài về học tại ĐHBK Hà Nội", LABEL, body, note)]
    check_numbers(sections, lines)
    write_update(SID, "26_trao_doi_quoc_te", front(
        SID, meta, "Hướng dẫn thủ tục chuyển trường dành cho du học sinh và sinh viên quốc tế",
        None, "du học sinh Việt Nam, sinh viên quốc tế chuyển từ trường nước ngoài", "Toàn văn trang."),
        sections)
    print(f"{SID}: {len(sections)} section")


if __name__ == "__main__":
    main()
