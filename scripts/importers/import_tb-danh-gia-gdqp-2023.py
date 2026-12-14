"""Import the ĐTĐH notice changing how GDQP-AN courses are graded (ctt.hust.edu.vn, bài viết 41370).

The page carries no posting date; its text says the rule applies "kể từ học kỳ 1 năm học
2023-2024", so the source_id year is the year the rule takes effect, and issued_on stays null.
The clean text is the notice verbatim (two sentences); only the page navigation is dropped.
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._vn_pdf import load_meta, write_update

SID = "tb-danh-gia-gdqp-2023"
LABEL = "Thông báo đánh giá học phần GDQP-AN (từ HK1 2023-2024)"


def main():
    meta, source = load_meta(SID)
    text = " ".join((Path(source).parent / "extracted.txt").read_text(encoding="utf-8").split())
    rule = ("Phòng Đào tạo thông báo kể từ học kỳ 1 năm học 2023-2024 các học phần thuộc khối kiến thức "
            "Giáo dục Quốc phòng và an ninh sẽ được đánh giá là ĐẠT nếu điểm học phần đạt từ mức D+ trở lên.")
    scope = ("Phương thức đánh giá này không áp dụng với các học phần Giáo dục quốc phòng và an ninh mà sinh viên "
             "đã tích lũy ở các kỳ trước đó.")
    assert rule in text and scope in text
    sections = [f"## Điều chỉnh cách đánh giá học phần GDQP-AN — {LABEL}\n\n"
                f"Thông báo điều chỉnh cách đánh giá kết quả học tập các học phần thuộc khối kiến thức "
                f"Giáo dục quốc phòng và an ninh (Phòng Đào tạo).\n\n{rule}\n\n{scope}"]
    front = {
        "source_id": SID,
        "title": "Thông báo điều chỉnh cách đánh giá kết quả học tập các học phần GDQP-AN",
        "doc_type": "thong_bao",
        "decision_number": None,
        "issued_on": None,
        "effective_from": "học kỳ 1 năm học 2023-2024",
        "supersedes": [],
        "validity": "chua_xac_nhan_hieu_luc",
        "applies_to": {"level": ["dai_hoc"], "cohorts": None,
                       "programs": "học phần GDQP-AN tích lũy từ HK1 2023-2024"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "trang_web",
        "scope": "Toàn văn thông báo (2 câu); trang không ghi ngày đăng.",
    }
    write_update(SID, "32_gdqp_gdtc", front, sections)
    print(f"{SID}: 1 section")


if __name__ == "__main__":
    main()
