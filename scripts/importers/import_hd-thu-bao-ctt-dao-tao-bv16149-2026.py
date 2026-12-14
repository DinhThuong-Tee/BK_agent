"""Import ctt.hust.edu.vn bài viết 16149: Tính năng thông báo ("Thư báo") của cổng thông tin đào tạo
(undated page)."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import UNDATED, check_numbers, cut, front, join_bare_links, load, section, tidy
from scripts.importers._vn_pdf import write_update

SID = "hd-thu-bao-ctt-dao-tao-bv16149-2026"
LABEL = "Mục Thư báo trên cổng thông tin đào tạo (CTT bài viết 16149)"


def main():
    meta, lines = load(SID)
    body = join_bare_links(tidy(cut(lines, "Cổng thông tin đào tạo đã được", "Sinh viên cần thường xuyên")))
    assert any("tại mục “Thư báo”." in line for line in body), body
    assert any(line.endswith("link sau: https://ctt-daotao.hust.edu.vn/") for line in body), body
    sections = [section("Xem thông báo chung và thông báo riêng ở mục Thư báo trên ctt-daotao", LABEL, body, UNDATED + ".")]
    check_numbers(sections, lines)
    write_update(SID, "18_he_thong_so", front(
        SID, meta, "Tính năng thông báo của cổng thông tin đào tạo", None, None, "Toàn văn trang."), sections)
    print(f"{SID}: {len(sections)} section")


if __name__ == "__main__":
    main()
