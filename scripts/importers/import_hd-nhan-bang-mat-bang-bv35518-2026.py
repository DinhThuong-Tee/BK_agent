"""Import ctt.hust.edu.vn bài viết 35518: nhận bằng (khóa cũ) và giấy chứng nhận thay bằng bị mất.

Undated page. Bài viết 35517 has the same title and nearly the same text (35518 adds
"hoặc thẻ căn cước công dân" and "Giấy thanh toán ra trường"); both are imported as
separate sources, differences listed in each verify.md. Also conflicts with bài viết 42
on the cohorts that must show GDTC/GDQP certificates.
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import UNDATED, check_numbers, cut, front, load, section, tidy
from scripts.importers._vn_pdf import write_update

BV = Path(__file__).stem.split("-bv")[1].split("-")[0]
SID = f"hd-nhan-bang-mat-bang-bv{BV}-2026"
LABEL = f"Nhận bằng và giấy chứng nhận thay bằng bị mất (CTT bài viết {BV})"
OTHER = {"35517": "35518", "35518": "35517"}[BV]

# Decision 20 (14/11/2026): superseded by the Ban Đào tạo procedure table (hd-thu-tuc-ban-dao-tao-2026);
# kept out of the index in data/corpus_review unless --index is given.
FOLDER = "data/corpus_updates" if "--index" in sys.argv else "data/corpus_review"


def main():
    meta, lines = load(SID)
    collect = tidy(cut(lines, "1-", ": Thứ 3"))
    lost = tidy(cut(lines, "2 -", "PHÒNG ĐÀO TẠO"))
    note = (UNDATED + f". Bài viết {OTHER} có cùng tiêu đề, nội dung gần giống. Trang này ghi \"khoá 45 trở về trước\" "
            "phải trình chứng chỉ quân sự, thể dục; bài viết 42 ghi \"từ khóa 45 đến khóa 50\" — khác nhau, giữ nguyên.")
    sections = [section("Giấy tờ và lịch nhận bằng tốt nghiệp cho sinh viên khóa cũ", LABEL, collect, note),
                section("Điều kiện cấp giấy chứng nhận tốt nghiệp thay bằng đại học bị mất", LABEL, lost,
                        UNDATED + ".")]
    check_numbers(sections, lines)
    write_update(SID, "16_ho_so_giay_to", front(
        SID, meta, "Hướng dẫn thủ tục xin nhận bằng hoặc xin giấy chứng nhận tốt nghiệp thay bằng bị mất",
        "sinh viên khóa cũ", None, "Toàn văn trang (mục 1 và 2)."), sections, FOLDER)
    print(f"{SID}: {len(sections)} sections")


if __name__ == "__main__":
    main()
