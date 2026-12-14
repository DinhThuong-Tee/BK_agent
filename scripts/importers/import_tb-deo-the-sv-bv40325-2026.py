"""Import ctt.hust.edu.vn bài viết 40325: Thông báo về việc thực hiện đeo thẻ sinh viên (undated page).

The notice cites Kế hoạch 791/KH-ĐHBK of 03/04/2023 and enforcement "Từ ngày 01/05/2023";
the page itself has no posting date. The HTML splits the text into fragments; they are
joined back into paragraphs (words unchanged).
"""

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import UNDATED, check_numbers, front, load
from scripts.importers._vn_pdf import write_update

SID = "tb-deo-the-sv-bv40325-2026"
LABEL = "Thông báo đeo thẻ sinh viên (CTT bài viết 40325)"


def paragraph(lines):
    return re.sub(r" ([.,;])", r"\1", " ".join(lines))


def main():
    meta, lines = load(SID)
    assert lines[0] == "Thông báo về việc thực hiện đeo thẻ sinh viên"
    grounds = paragraph(lines[1:lines.index("Nhằm đảm bảo thực hiện tốt công tác trật tự an ninh trường học và góp phần "
                                             "xây dựng hình ảnh và thương hiệu nhà trường.") + 1])
    start = next(i for i, l in enumerate(lines) if l.startswith("Đại học Bách khoa Hà Nội thông báo"))
    rule = paragraph(lines[start:])
    for needle in ("Từ ngày 01/05/2023, Phòng Công tác Sinh viên", "có quyền từ chối, không cho sinh viên không đeo thẻ",
                   "sẽ bị xử lý theo quy chế Công tác Sinh viên"):
        assert needle in rule, needle
    note = UNDATED + "; nội dung nêu mốc \"Từ ngày 01/05/2023\" và tên \"Phòng Công tác Sinh viên\" như trên trang."
    sections = [f"## Quy định đeo thẻ sinh viên khi vào trường — {LABEL}\n\n{grounds}\n\n{rule}\n\nGhi chú biên tập: {note}"]
    check_numbers(sections, lines)
    write_update(SID, "16_ho_so_giay_to", front(
        SID, meta, "Thông báo về việc thực hiện đeo thẻ sinh viên", None, None, "Toàn văn thông báo.",
        doc_type="thong_bao"), sections)
    print(f"{SID}: 1 section")


if __name__ == "__main__":
    main()
