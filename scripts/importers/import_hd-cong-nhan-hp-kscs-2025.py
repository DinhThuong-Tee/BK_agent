"""Import Hướng dẫn công nhận học phần vào chương trình đào tạo Kỹ sư chuyên sâu (KSCS).

Source: 4-page PDF on ctt.hust.edu.vn (bài viết 44490). Page 1 and the captions on
pages 2 and 4 are a text layer; pages 2–4 are mostly screenshots of ctt-sis.hust.edu.vn.
Only the instructional text shown in the screenshots is transcribed by hand (marked
"[đã chép tay từ ảnh trang N]"); the sample student's data in the screenshots is not.
The PDF carries no number or date; its file metadata says 23/01/2025.
"""

from pathlib import Path
import re
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import load_meta, repair_vietnamese, write_update

SID = "hd-cong-nhan-hp-kscs-2025"
LABEL = "Hướng dẫn công nhận học phần vào CTĐT Kỹ sư chuyên sâu"

MENU = """[đã chép tay từ ảnh trang 2] Trên ctt-sis.hust.edu.vn, nhóm chức năng "KỸ SƯ CHUYÊN SÂU ĐẶC THÙ" có hai mục:
- "Xác nhận học phần học trước ở Cử nhân" (chọn học phần KSCS đã tích lũy khi đang học cử nhân);
- "Lấy HP cử nhân vào BĐ tốt nghiệp kỹ sư" (chọn học phần từ bảng điểm tốt nghiệp cử nhân)."""

SCREEN_3 = """[đã chép tay từ ảnh trang 3] Màn hình "CHỌN HỌC PHẦN TÍCH LŨY TRƯỚC BẬC CỬ NHÂN VÀO CTĐT KỸ SƯ CHUYÊN SÂU", mục "Các học phần học trước ở Cử nhân":
- Đây là bảng tổng hợp các học phần mà sinh viên đã học tích lũy trước ở bậc Cử nhân. Sinh viên được phép tích chọn các học phần mong muốn để công nhận vào CTĐT Kỹ sư chuyên sâu tại bảng này.
- Điều kiện áp dụng: Sinh viên chỉ được công nhận tối đa 15 tín chỉ của các học phần đã học tích lũy trước.
- Khi đã chọn và bấm "Gửi đăng ký các HP đã chọn" sẽ KHÔNG được phép điều chỉnh lại danh mục này nữa, do đó sinh viên cần cân nhắc lựa chọn đúng học phần mong muốn.
- Chú thích cột: [1] Điểm của học phần khi được công nhận vào CTĐT Kỹ sư chuyên sâu; [2] Số tín chỉ của học phần đã học; [3] Số tín chỉ được tính nếu chọn vào CTĐT Kỹ sư chuyên sâu."""

SCREEN_4 = """[đã chép tay từ ảnh trang 4] Màn hình "CHỌN HỌC PHẦN TỪ CỬ NHÂN ĐỂ TÍCH HỢP VÀO BẢNG ĐIỂM CTĐT KỸ SƯ CHUYÊN SÂU", mục "Các học phần có thể chuyển từ Cử nhân":
1. Sinh viên theo học CTĐT tích hợp từ Cử nhân - Kỹ sư chuyên sâu được phép công nhận tối đa 12 tín chỉ từ bảng điểm tốt nghiệp Cử nhân vào CTĐT Kỹ sư chuyên sâu. Các học phần được phép công nhận tích hợp phải thuộc khối Mô đun định hướng trong CTĐT Cử nhân, không bao gồm Thực tập tốt nghiệp và Đồ án tốt nghiệp cử nhân/Đồ án nghiên cứu cử nhân.
2. Các học phần được công nhận tích hợp này sẽ ghi điểm R trong bảng điểm Kỹ sư chuyên sâu và không tính vào điểm CPA tốt nghiệp CTĐT Kỹ sư chuyên sâu, chỉ tính vào tổng tín chỉ tích lũy.
3. Tổng số tín chỉ của CTĐT Kỹ sư chuyên sâu sẽ là: 12 tín chỉ được công nhận (điểm R) + 48 tín chỉ cần học = 60 tín chỉ.
4. Bảng sau đây là các học phần sinh viên có thể chọn để tích hợp vào bảng điểm Kỹ sư chuyên sâu. Lưu ý: khi đã chọn và gửi đăng ký sẽ KHÔNG thể điều chỉnh được, do đó sinh viên cần chú ý khi lựa chọn.
- Chú thích cột: [1] Điểm của học phần khi được tích hợp vào bảng điểm Kỹ sư chuyên sâu; [2] Số tín chỉ được tính vào tổng số tín chỉ tích lũy của CTĐT Kỹ sư chuyên sâu; [3] Chỉ là ký hiệu quản lý trên hệ thống phần mềm."""


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 4
        page1 = pdf.pages[0].extract_text()
    text, changes = repair_vietnamese(page1)
    assert not changes, changes
    text = re.sub(r"\nTrang 1/4\s*$", "", text.strip())
    body = text.split("VÀO CHƯƠNG TRÌNH ĐÀO TẠO KỸ SƯ CHUYÊN SÂU\n", 1)[1]
    parts = re.split(r"(?m)^(I|II|III)\. ([^\n]+)\n", body)
    assert parts[1::3] == ["I", "II", "III"], parts[1::3]
    sections = []
    for roman, title, content in zip(parts[1::3], parts[2::3], parts[3::3]):
        content = content.replace("\no ", "\n- ").replace("\n▪ ", "\n  - ")
        content = normalize_pdf_lines(content.strip())
        if roman == "III":
            content += "\n2. Chọn mục tương ứng để thực hiện các thủ tục đã nêu tại Mục II của bản hướng dẫn này.\n\n" + MENU
        sections.append(f"## Mục {roman} — {LABEL}: {title.strip().rstrip(':')}\n\n{content}")
    sections.append(f"## Giao diện chọn học phần KSCS đã tích lũy khi học cử nhân — {LABEL}\n\n{SCREEN_3}")
    sections.append(f"## Giao diện chọn học phần từ bảng điểm tốt nghiệp cử nhân — {LABEL}\n\n{SCREEN_4}")
    joined = "\n".join(sections)
    assert "tối đa 15 tín chỉ học trước" in joined and "= 60 tín\nchỉ" not in joined and "60 tín chỉ (tối thiểu)" in joined
    front = {
        "source_id": SID,
        "title": "Hướng dẫn công nhận học phần vào chương trình đào tạo Kỹ sư chuyên sâu",
        "doc_type": "huong_dan",
        "decision_number": None,
        "issued_on": None,
        "effective_from": "không ghi trên văn bản (metadata PDF 23/01/2025)",
        "supersedes": [],
        "validity": "chua_xac_nhan_hieu_luc",
        "applies_to": {"level": ["kscs"], "cohorts": None,
                       "programs": "KSCS theo chương trình tích hợp (mục I)"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": "Trang 1 (text) và phần hướng dẫn trong ảnh chụp màn hình trang 2–4; không chép dữ liệu sinh viên mẫu.",
    }
    write_update(SID, "07_chuong_trinh", front, sections)
    print(f"{SID}: {len(sections)} sections")


if __name__ == "__main__":
    main()
