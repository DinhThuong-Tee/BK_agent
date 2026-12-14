"""Import ctt.hust.edu.vn bài viết 34476: Triển khai chức năng "Tra cứu điểm kỳ mới nhất" để phục vụ
công tác phúc tra (undated page)."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import UNDATED, check_numbers, cut, front, join_bare_links, load, section, tidy
from scripts.importers._vn_pdf import write_update

SID = "tb-tra-cuu-diem-ky-moi-nhat-bv34476-2026"
LABEL = "Tra cứu điểm kỳ mới nhất phục vụ phúc tra (CTT bài viết 34476)"


def main():
    meta, lines = load(SID)
    body = join_bare_links(tidy(cut(lines, "PHÒNG ĐÀO TẠO THÔNG BÁO", "Nếu có thắc mắc về điểm số")))
    assert any("https://ctt-daotao.hust.edu.vn/ --> Kết quả học tập --> Kiểm tra nhập điểm kỳ mới nhất" in line
               for line in body), body
    note = (UNDATED + "; trang ghi thời gian phúc tra \"do Viện giảng dạy quy định\" (tên đơn vị như trên trang). "
            "Tiêu đề trang viết \"Tra cứ điểm\", thân trang viết \"TRA CỨU ĐIỂM\".")
    sections = [section("Xem điểm kỳ hiện tại trên ctt-daotao để phúc tra điểm", LABEL, body, note)]
    check_numbers(sections, lines)
    write_update(SID, "04_phuc_khao", front(
        SID, meta, "Triển khai chức năng \"Tra cứu điểm kỳ mới nhất\" để phục vụ công tác phúc tra", None, None,
        "Toàn văn thông báo.", doc_type="thong_bao"), sections)
    print(f"{SID}: {len(sections)} section")


if __name__ == "__main__":
    main()
