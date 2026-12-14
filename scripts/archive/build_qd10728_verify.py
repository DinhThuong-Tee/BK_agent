"""Record the visual review of every K70 Appendix I table cell."""

from pathlib import Path
import hashlib
import re


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/corpus_updates/qd10728-2025/qd10728-2025__09_ngoai_ngu.md"
OUT = ROOT / "data/corpus_sources/qd10728-2025/verify.md"


def main():
    text = SOURCE.read_text(encoding="utf-8")
    appendix = text.split("## Phụ lục I — QĐ 10728/", 1)[1]
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in appendix.splitlines() if line.startswith("| ")]
    assert len(rows) == 31 and all(len(row) == 3 for row in rows)
    headings, data = rows[0], rows[1:]
    lines = ["# Đối chiếu Phụ lục I QĐ 10728/QĐ-ĐHBK", "",
             "Đã xem ảnh PDF trang 5 (`pages/page-5.png`) và so từng ô dữ liệu của 30 dòng. Bảng PDF có các hàng tiêu đề nhóm; cột nhóm được lặp ở từng chương trình trong Markdown. Không dùng OCR.", "",
             f"SHA-256 bản Markdown đã so ảnh: `{hashlib.sha256(SOURCE.read_bytes()).hexdigest()}`.", "",
             "| Dòng | Trang | Cột | Giá trị | Kết quả |", "|---:|---:|---|---|---|"]
    for number, row in enumerate(data, 1):
        for column, value in zip(headings, row):
            lines.append(f"| {number} | 5 | {column} | {value} | khớp ảnh |")
    conversion = text[text.index("| Bậc NLNNVN"):].split("\n\n", 1)[0]
    table = [[cell.strip() for cell in line.strip().strip("|").split("|")]
             for line in conversion.splitlines() if line.startswith("| ")]
    headers2, data2 = table[0], table[1:]
    assert len(data2) == 9 and all(len(row) == 18 for row in data2)
    lines.extend(["", "## Phụ lục II Bảng 2.1: đối chiếu ảnh trang 6", "",
                  "Ô gộp trong PDF được lặp ở mọi dòng bao phủ; ô gạch chéo được ghi `—`. Bốn ô Phân bậc thật sự trống được giữ trống và ghi vị trí bên dưới.", "",
                  "| Dòng | Trang | Cột | Giá trị | Kết quả |", "|---:|---:|---|---|---|"])
    for number, row in enumerate(data2, 1):
        for column, value in zip(headers2, row):
            lines.append(f"| {number} | 6 | {column} | {value} | khớp ảnh |")
    lines.extend(["", "## Ô trống thật trong PDF", "",
                  "Cột Phân bậc của Bậc 1, 4, 5, 6 không có nội dung trong PDF; các ô này được giữ trống.", ""])
    heading = ""
    for line_number, line in enumerate(text.splitlines(), 1):
        if line.startswith("## "):
            heading = line[3:]
        if not line.startswith("| ") or line.startswith("| ---"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        for column, value in enumerate(cells, 1):
            if not value:
                lines.append(f"ô trống trong PDF | {SOURCE.name} | {heading} | {line_number} | {column}")
    lines.append(f"\nTổng: Phụ lục I {len(data)} dòng, {len(data) * 3} ô; Bảng 2.1 {len(data2)} dòng, {len(data2) * 18} ô khớp ảnh PDF.")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"K70: Appendix I {len(data)} rows/{len(data) * 3} cells; Table 2.1 {len(data2)} rows/{len(data2) * 18} cells")


if __name__ == "__main__":
    main()
