"""Import ctt.hust.edu.vn forms-list pages (bài viết 96, 77, 95): form names and their links.

Each page is a list of links; the forms' own content is not imported. Undated pages.
This one file serves the three source_ids through FORM_PAGES; the per-source importers
import_hd-bieu-mau-*-2026.py call main() with their source_id.
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import UNDATED, front, load, link_rows
from scripts.importers._vn_pdf import md_table, write_update

FORM_PAGES = {
    "hd-bieu-mau-nghi-hoc-bv96-2026": {
        "topic": "16_ho_so_giay_to",
        "title": "Biểu mẫu xin nghỉ, xin thôi học, xin tiếp nhận trở lại, chuyển trường",
        "note": " Mọi link trên trang này dẫn tới cùng một trang sổ tay sinh viên (sv-ctt.hust.edu.vn, mục 69), "
                "không dẫn tới file biểu mẫu.",
    },
    "hd-bieu-mau-hoc-tap-bv77-2026": {
        "topic": "16_ho_so_giay_to",
        "title": "Biểu mẫu về học tập",
        "note": " Một số link dẫn tới file .docx, một link tới SharePoint của HUST, số còn lại tới trang sổ tay sinh viên.",
    },
    "hd-bieu-mau-datn-tn-bv95-2026": {
        "topic": "06_datn_tot_nghiep",
        "title": "Biểu mẫu về xét nhận Đồ án (Khóa luận) tốt nghiệp, xét tốt nghiệp ra trường",
        "note": " Tên file đơn thắc mắc xét tốt nghiệp là MAU-DON-THAC-MAC-TN-18052021.doc; trang ghi \"cập nhật ngày 18/05\".",
    },
}


def main(sid: str) -> None:
    spec = FORM_PAGES[sid]
    meta, lines = load(sid)
    assert lines[0] == spec["title"], lines[0]
    names = [l["text"] for l in meta["links"]]
    # Every link text is a line of the page (extracted text now carries the address: "name (https://…)").
    assert all(any(line == name or line.startswith(name + " (") for line in lines) for name in names), names
    assert lines[1].isupper()  # the page repeats its title in capitals; that duplicate line is not copied
    table = md_table(["Biểu mẫu", "Link"], link_rows(meta, names))
    label = f"{spec['title']} (CTT bài viết {sid.split('-bv')[1].split('-')[0]})"
    text = (f"## Danh sách biểu mẫu và link — {label}\n\n{table}\n\n"
            f"Ghi chú biên tập: {UNDATED}.{spec['note']} Chỉ ghi tên và link biểu mẫu, không nhập nội dung file.")
    write_update(sid, spec["topic"], front(sid, meta, spec["title"], None, None,
                                           "Danh sách tên biểu mẫu và link trên trang."), [text])
    print(f"{sid}: {len(names)} forms")


if __name__ == "__main__":
    main(Path(__file__).stem.removeprefix("import_"))
