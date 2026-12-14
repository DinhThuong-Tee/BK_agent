"""Import the official form "Đơn đề nghị cấp bản sao văn bằng tốt nghiệp" (.docx on ctt-sis.hust.edu.vn),
linked from row 38 of the Ban Đào tạo procedure table (CTSV handbook article 69, updated 17/10/2026).

The form has no date; it is the form the current handbook article points to. Its "CÁC LƯU Ý" part
states the documents to bring, who may request a copy and who may collect it. Lines are taken verbatim
from extracted.txt (paragraph text of word/document.xml); lone check boxes ("☐") and the dotted
answer line are left out of the field list.
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import check_numbers, cut, section
from scripts.importers._vn_pdf import load_meta, write_update

ROOT = Path(__file__).resolve().parents[2]
SID = "hd-mau-don-ban-sao-van-bang-2026"
LABEL = "Mẫu đơn đề nghị cấp bản sao văn bằng tốt nghiệp (Ban Đào tạo)"


def main():
    meta, _ = load_meta(SID)
    lines = [l.strip() for l in (ROOT / "data/corpus_sources" / SID / "extracted.txt").read_text(encoding="utf-8").splitlines()
             if l.strip()]
    assert lines[2] == "ĐƠN ĐỀ NGHỊ CẤP BẢN SAO VĂN BẰNG TỐT NGHIỆP"
    fields = [l for l in cut(lines, "ĐƠN ĐỀ NGHỊ CẤP BẢN SAO", "Tôi cam đoan") if l != "☐" and not l.startswith("……")]
    papers = cut(lines, "CÁC LƯU Ý:", "- Bảng điểm cũ")
    people = cut(lines, "2. Người có quyền yêu cầu", "3.2 Cha, mẹ, con")
    for needle, part in (("(không cần công chứng)", papers), ("mang kèm bản chính để đối chiếu", papers),
                         ("Phong bì có dán tem", papers), ("giấy ủy quyền có chứng thực của Ủy ban nhân dân", people),
                         ("gửi tới người nhận qua đường bưu điện", people)):
        assert any(needle in line for line in part), needle
    where = ("mẫu đơn .docx (ctt-sis.hust.edu.vn) do bảng thủ tục Ban Đào tạo dòng 38 \"Cấp bản sao văn bằng\" dẫn tới; "
             "nơi nộp, email: xem hd-thu-tuc-ban-dao-tao-2026 dòng 38")
    sections = [
        section("Giấy tờ cần nộp kèm khi xin cấp bản sao bằng tốt nghiệp, bảng điểm tốt nghiệp", LABEL, papers,
                where + ". Mẫu đơn không nêu thời gian xử lý."),
        section("Người có quyền xin cấp bản sao văn bằng, nhận bản sao qua bưu điện hoặc nhận thay", LABEL, people, where + "."),
        section("Thông tin cần khai trong đơn đề nghị cấp bản sao văn bằng tốt nghiệp", LABEL, fields,
                where + "; bỏ các ô đánh dấu trống và dòng chấm để điền."),
    ]
    check_numbers(sections, lines)
    front = {
        "source_id": SID,
        "title": "Đơn đề nghị cấp bản sao văn bằng tốt nghiệp (mẫu và lưu ý)",
        "doc_type": "huong_dan",
        "decision_number": None,
        "issued_on": None,
        "effective_from": None,
        "supersedes": [],
        "validity": "hien_hanh",
        "applies_to": {"level": ["dai_hoc"], "cohorts": None, "programs": None},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": ("Toàn văn phần lưu ý và các mục cần khai của mẫu đơn (không ghi ngày) do bài sổ tay CTSV mục 69 "
                  "cập nhật 17/10/2026 dẫn tới."),
    }
    write_update(SID, "16_ho_so_giay_to", front, sections)
    print(f"{SID}: {len(sections)} sections")


if __name__ == "__main__":
    main()
