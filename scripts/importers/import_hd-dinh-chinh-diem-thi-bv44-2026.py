"""Import ctt.hust.edu.vn bài viết 44: Quy trình về việc đính chính, sửa sai điểm thi (undated page).

The procedure is addressed to lecturers/units. The page numbers its sub-items "2.1" then
"3.2"; kept as printed. Two linked .docx forms are listed with their URLs (not their content).
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import UNDATED, check_numbers, cut, front, load, section, tidy, url
from scripts.importers._vn_pdf import md_table, write_update

SID = "hd-dinh-chinh-diem-thi-bv44-2026"
LABEL = "Quy trình đính chính, sửa sai điểm thi (CTT bài viết 44)"


def main():
    meta, lines = load(SID)
    forms = sorted({l["href"] for l in meta["links"]}, key=lambda h: "phuctra" in h)
    assert len(forms) == 2 and "dinhchinh" in forms[0]
    note = UNDATED + "; quy trình dành cho giáo viên/đơn vị, nêu Phòng ĐTĐH, Phòng ĐT, Khoa, Viện như trên trang."
    wrong = tidy(cut(lines, "1. Trường hợp giáo viên", "- 1 bản Phô tô bài thi"))
    review = tidy(cut(lines, "2. Trường hợp điểm thi thay đổi", "- Nộp biên bản chấm phúc tra"))
    deadline = tidy(cut(lines, "Chú ý:", "PHÒNG ĐÀO TẠO"))
    table = md_table(["Trường hợp", "Biểu mẫu (link trên trang)"],
                     [[wrong[0], url(forms[0])], [review[0], url(forms[1])]])  # case titles as on the page
    sections = [
        section("Trường hợp giáo viên vào điểm sai", LABEL, wrong, note),
        section("Sửa điểm khi điểm thi thay đổi sau phúc tra", LABEL, review,
                note + " Trang đánh số mục con \"2.1\" rồi \"3.2\", giữ nguyên."),
        section("Thời hạn nhận sửa điểm và biểu mẫu", LABEL, deadline + ["", table], note),
    ]
    check_numbers(sections, lines)
    write_update(SID, "04_phuc_khao", front(
        SID, meta, "Quy trình về việc đính chính, sửa sai điểm thi", None, "giảng viên, đơn vị chấm thi",
        "Toàn văn quy trình (mục 1, 2, Chú ý) và link 2 biểu mẫu .docx (không nhập nội dung biểu mẫu)."), sections)
    print(f"{SID}: {len(sections)} sections")


if __name__ == "__main__":
    main()
