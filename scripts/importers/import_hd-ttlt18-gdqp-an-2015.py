"""Import Thông tư liên tịch 18/2015/TTLT-BGDĐT-BLĐTBXH (08/9/2015): dạy, học và đánh giá môn học GDQP&AN.

National joint circular (Công báo số 1003+1004, 25/9/2015), PDF with a text layer, hosted on
ctt.hust.edu.vn and linked from the CTSV handbook item 15 "Quy định về việc miễn học các học
phần Giáo dục Quốc phòng - An ninh … (quy định tại Điều 4)". Điều 4 lists who is exempted
from or may postpone GDQP&AN. Whether the circular is still in force in 2026 has not been
checked against a newer national text, so validity stays "chua_xac_nhan_hieu_luc".
"""

from pathlib import Path
import re
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._vn_pdf import article_sections, load_meta, page_texts, repair_vietnamese, write_update

SID = "hd-ttlt18-gdqp-an-2015"
LABEL = "Thông tư liên tịch 18/2015 về GDQP&AN"
GAZETTE = re.compile(r"(?m)^(?:\d+ )?CÔNG BÁO/Số 1003 \+ 1004/Ngày 25-9-2015(?: \d+)?\n")


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 6
        text = GAZETTE.sub("", "\n".join(page_texts(pdf)))
    text, changes = repair_vietnamese(text)
    assert not changes, changes
    assert "CÔNG BÁO" not in text
    body = text[text.index("Chương I\n"):text.index("KT. BỘ TRƯỞNG")]
    sections = [s for _, s in article_sections(body, LABEL, 15)]
    joined = "\n".join(sections)
    for needle in ("Học sinh, sinh viên là người nước ngoài", "đạt từ 5 điểm trở lên theo thang điểm 10",
                   "đã hoàn thành nghĩa vụ quân sự, công an nhân dân", "đang mang thai hoặc trong thời gian nghỉ chế độ",
                   "kể từ ngày 23 tháng 10 năm 2015", "không quá 150 người"):
        assert needle in " ".join(joined.split()), needle
    front = {
        "source_id": SID,
        "title": "Thông tư liên tịch quy định tổ chức dạy, học và đánh giá kết quả học tập môn học GDQP&AN",
        "doc_type": "quy_dinh",
        "decision_number": "18/2015/TTLT-BGDĐT-BLĐTBXH",
        "issued_on": "2015-09-08",
        "effective_from": "2015-10-23 (Điều 14)",
        "supersedes": [],
        "validity": "chua_xac_nhan_hieu_luc",
        "applies_to": {"level": ["dai_hoc"], "cohorts": None,
                       "programs": "văn bản nhà nước; sổ tay CTSV HUST dẫn Điều 4 (miễn học GDQP-AN)"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": "Toàn văn Điều 1–15 (bỏ phần căn cứ và chữ ký). Văn bản của Bộ GD&ĐT và Bộ LĐTBXH, không phải văn bản riêng của HUST.",
    }
    write_update(SID, "32_gdqp_gdtc", front, sections)
    print(f"{SID}: {len(sections)} articles")


if __name__ == "__main__":
    main()
