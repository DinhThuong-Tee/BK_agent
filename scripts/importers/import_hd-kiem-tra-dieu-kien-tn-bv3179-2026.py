"""Import ctt.hust.edu.vn bài viết 3179: Hướng dẫn kiểm tra điều kiện tốt nghiệp (undated page)."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import UNDATED, check_numbers, cut, front, load, section, tidy
from scripts.importers._vn_pdf import write_update

SID = "hd-kiem-tra-dieu-kien-tn-bv3179-2026"
LABEL = "Hướng dẫn kiểm tra điều kiện tốt nghiệp (CTT bài viết 3179)"


def main():
    meta, lines = load(SID)
    body = tidy(cut(lines, "Để tạo điều kiện thuận lợi", "Phần kết quả việc xét tốt nghiệp"))
    note = UNDATED + "; các bước dẫn tới cổng ctt-daotao.hust.edu.vn như trên trang."
    sections = [section("Tự kiểm tra điều kiện xét tốt nghiệp trên cổng đào tạo", LABEL, body, note)]
    check_numbers(sections, lines)
    write_update(SID, "06_datn_tot_nghiep", front(
        SID, meta, "Hướng dẫn kiểm tra điều kiện tốt nghiệp", None, None,
        "Toàn văn hướng dẫn (các bước 1–3 và 3 lựa chọn)."), sections)
    print(f"{SID}: {len(sections)} section")


if __name__ == "__main__":
    main()
