"""Import ctt.hust.edu.vn bài viết 51636: Về việc xét, cấp học bổng Trần Đại Nghĩa học kỳ I năm học
2026-2027 (undated page; linked from CTSV handbook article 61 "Học bổng").

The HTML splits sentences into fragments ("-" bullets, "Tại đây" link text, a URL, lower-case
continuations); they are joined back without changing words.
"""

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import UNDATED, check_numbers, cut, front, join_bare_links, load, section
from scripts.importers._vn_pdf import write_update

SID = "tb-hoc-bong-tdn-20261-bv51636-2026"
LABEL = "Xét học bổng Trần Đại Nghĩa học kỳ 2026.1 (CTT bài viết 51636)"


def join(lines):
    out = []
    for line in lines:
        if out and out[-1] in ("-", "- "):
            out[-1] = "- " + line
        # "Tại đây" is a link; the extracted text keeps its address: "Tại đây (https://…)".
        elif out and (re.fullmatch(r"Tại đây(?: \(https?://[^)]*\))?", line)
                      or re.search(r"Tại đây(?: \(https?://[^)]*\))?$", out[-1])
                      or (re.match(r"[a-zà-ỹđ]", line) and not re.match(r"[a-zđ]\) ", line))):
            out[-1] = out[-1] + " " + line
        else:
            out.append(line)
    return join_bare_links(out)


def main():
    meta, lines = load(SID)
    assert lines[0] == "Về việc xét, cấp học bổng Trần Đại Nghĩa học kỳ I năm học 2026-2027"
    who = join(cut(lines, "1. Đối tượng được đăng ký", "- Sinh viên diện chế độ chính sách"))
    money = join(cut(lines, "2. Mức học bổng", "b) Hồ sơ minh chứng sinh viên gặp"))
    steps = join(cut(lines, "4. Quy trình đăng ký", "- Kết quả xét học bổng"))
    for needle, part in (("từ 72,47/100 trở lên", who), ("Điểm rèn luyện của học kỳ 2025.2 ≥ 50", who),
                         ("(quy định tại Nghị định số 179/2026/NĐ-CP)", who),
                         ("5 triệu đồng và 10 triệu đồng", money), ("(theo mẫu Tại đây (https://ctt.hust.edu.vn/Upload/Nguy%E1%BB%85n%20Vi%E1%BB%87t%20Ti%E1%BA%BFn/files/M%E1%BA%ABu%20%C4%91%C6%A1n%20h%E1%BB%8Dc%20b%E1%BB%95ng%20T%C4%90N.docx) và không cần xác nhận", money),
                         ("https://qldt.hust.edu.vn/ mục học bổng và hoàn thành việc nộp hồ sơ", steps),
                         ("trước 16h30 thứ Sáu ngày 09/10/2026", steps)):
        assert any(needle in line for line in part), needle
    note = UNDATED + "; nội dung là đợt xét học kỳ 2026.1, hạn nộp hồ sơ 09/10/2026"
    sections = [
        section("Đối tượng được đăng ký và trường hợp không xét học bổng Trần Đại Nghĩa học kỳ 2026.1", LABEL, who,
                note + ". Quy định chung: hd-hoc-bong-tdn-2026."),
        section("Mức học bổng Trần Đại Nghĩa theo nhóm và hồ sơ đăng ký học kỳ 2026.1", LABEL, money,
                note + "; \"Tại đây\" là link mẫu đơn (file .docx trên ctt.hust.edu.vn)."),
        section("Đăng ký trên eHUST/qldt, nộp hồ sơ giấy và thời gian công bố kết quả học kỳ 2026.1", LABEL, steps, note + "."),
    ]
    check_numbers(sections, lines)
    write_update(SID, "12_hoc_bong", front(
        SID, meta, "Về việc xét, cấp học bổng Trần Đại Nghĩa học kỳ I năm học 2026-2027", "K67–K71", None,
        "Toàn văn thông báo (mục 1–4).", doc_type="thong_bao"), sections)
    print(f"{SID}: {len(sections)} sections")


if __name__ == "__main__":
    main()
