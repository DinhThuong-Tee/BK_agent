"""Import ctt.hust.edu.vn bài viết 33321: Thông báo điều chỉnh khung giờ lên lớp (undated page).

The notice says the timetable applies "từ kỳ 2 năm học 2018-2019 … (theo Quyết định số
80/QĐ-ĐHBK-ĐT)". The page lists the 14 periods as fragmented bullet lines; they are put into
one table (Kíp | Tiết | Giờ học | Nghỉ sau tiết). Every time and break line is taken from
the page and checked.
"""

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import UNDATED, front, load
from scripts.importers._vn_pdf import md_table, write_update

SID = "tb-khung-gio-len-lop-bv33321-2026"
LABEL = "Khung giờ lên lớp (CTT bài viết 33321)"


def main():
    meta, lines = load(SID)
    intro = next(l for l in lines if l.startswith("Trường Đại học Bách khoa Hà Nội thông báo"))
    text = " ".join(l for l in lines if l != "§")
    shifts = list(re.finditer(r"KÍP (SÁNG|CHIỀU|TỐI):", text))
    rows = []
    for i, shift in enumerate(shifts):
        end = shifts[i + 1].start() if i + 1 < len(shifts) else len(text)
        part = text[shift.end():end]
        for m in re.finditer(r"Tiết (\d+): ?(\d+h\d+) ?– ?(\d+h\d+)(?: (Nghỉ 10 phút giữa tiết \d+ và tiết \d+))?", part):
            rows.append([f"Kíp {shift[1].lower()}", m[1], f"{m[2]} – {m[3]}", m[4] or "—"])
    assert [r[1] for r in rows] == [str(n) for n in range(1, 15)], rows
    assert rows[0][2] == "6h45 – 7h30" and rows[13][2] == "18h30 – 19h15"
    breaks = [r[3] for r in rows if r[3] != "—"]
    assert len(breaks) == text.count("Nghỉ 10 phút")
    table = md_table(["Kíp", "Tiết", "Giờ học", "Nghỉ sau tiết"], rows)
    note = (UNDATED + "; trang nêu áp dụng từ kỳ 2 năm học 2018-2019 theo Quyết định số 80/QĐ-ĐHBK-ĐT. "
            "Cột \"Nghỉ sau tiết\" chép dòng \"Nghỉ 10 phút …\" ngay sau tiết đó trên trang; \"—\" = trang không ghi giờ nghỉ sau tiết đó.")
    sections = [f"## Giờ bắt đầu, kết thúc 14 tiết học (kíp sáng, chiều, tối) — {LABEL}\n\n{intro}\n\n{table}\n\n"
                f"Ghi chú biên tập: {note}"]
    write_update(SID, "15_ke_hoach", front(
        SID, meta, "Thông báo về việc điều chỉnh khung giờ lên lớp", None, None,
        "Toàn bộ khung giờ 14 tiết trên trang.", doc_type="thong_bao"), sections)
    print(f"{SID}: {len(rows)} periods")


if __name__ == "__main__":
    main()
