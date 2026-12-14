"""Import ctt.hust.edu.vn bài viết 42: Quy định về việc xin nhận bằng tốt nghiệp (undated page).

Conflicts with bài viết 35517/35518 on which cohorts must show GDTC/GDQP certificates
("khóa 45 đến khóa 50" here, "khoá 45 trở về trước" there). Both are kept verbatim;
see notes/can-quyet-dinh.md.
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import UNDATED, check_numbers, cut, front, load, section, tidy
from scripts.importers._vn_pdf import write_update

SID = "hd-nhan-bang-tn-bv42-2026"
LABEL = "Thủ tục nhận bằng tốt nghiệp (CTT bài viết 42)"

# Decision 20 (14/11/2026): superseded by the Ban Đào tạo procedure table (hd-thu-tuc-ban-dao-tao-2026);
# kept out of the index in data/corpus_review unless --index is given.
FOLDER = "data/corpus_updates" if "--index" in sys.argv else "data/corpus_review"


def main():
    meta, lines = load(SID)
    body = tidy(cut(lines, "Hướng dẫn thủ tục xin nhận Bằng", "PHÒNG ĐÀO TẠO"))
    assert any("từ khóa 45 đến khóa 50" in line for line in body)
    note = (UNDATED + ". Trang này ghi \"từ khóa 45 đến khóa 50\" phải trình chứng chỉ GDTC và GDQP, "
            "còn bài viết 35517/35518 ghi \"khoá 45 trở về trước\" phải trình chứng chỉ quân sự, thể dục — "
            "hai trang khác nhau, giữ nguyên cả hai.")
    sections = [section("Giấy tờ và lịch nhận bằng tốt nghiệp cho sinh viên khóa cũ", LABEL, body, note)]
    check_numbers(sections, lines)
    write_update(SID, "16_ho_so_giay_to", front(
        SID, meta, "Quy định về việc xin nhận bằng tốt nghiệp", "sinh viên khóa cũ", None,
        "Toàn văn trang."), sections, FOLDER)
    print(f"{SID}: {len(sections)} section")


if __name__ == "__main__":
    main()
