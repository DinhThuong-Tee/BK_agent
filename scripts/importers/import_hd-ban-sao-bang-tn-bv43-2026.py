"""Import ctt.hust.edu.vn bài viết 43: Quy định về đề nghị cấp bản sao bằng tốt nghiệp (undated page)."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import UNDATED, check_numbers, cut, front, load, section, tidy
from scripts.importers._vn_pdf import write_update

SID = "hd-ban-sao-bang-tn-bv43-2026"
LABEL = "Thủ tục cấp bản sao bằng tốt nghiệp (CTT bài viết 43)"

# Decision 20 (14/11/2026): superseded by the Ban Đào tạo procedure table (hd-thu-tuc-ban-dao-tao-2026);
# kept out of the index in data/corpus_review unless --index is given.
FOLDER = "data/corpus_updates" if "--index" in sys.argv else "data/corpus_review"


def main():
    meta, lines = load(SID)
    body = tidy(cut(lines, "Hướng dẫn thủ tục đề nghị cấp bản sao", "PHÒNG ĐÀO TẠO ĐẠI HỌC"))
    note = (UNDATED + "; trang ghi \"Chứng minh nhân dân\" và địa điểm \"nhà C1 phòng 202A – Bàn số 7\". "
            "Thủ tục giấy chứng nhận thay bằng bị mất: xem bài viết 35517/35518.")
    sections = [section("Hồ sơ và thời gian nhận bản sao bằng tốt nghiệp đại học", LABEL, body, note)]
    check_numbers(sections, lines)
    write_update(SID, "16_ho_so_giay_to", front(
        SID, meta, "Quy định về đề nghị cấp bản sao bằng tốt nghiệp", None, None,
        "Toàn văn trang."), sections, FOLDER)
    print(f"{SID}: {len(sections)} section")


if __name__ == "__main__":
    main()
