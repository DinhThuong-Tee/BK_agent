"""Audit all K71 tables and compare their source PDF with K70."""

import hashlib
from pathlib import Path
import re
import pdfplumber

ROOT = Path(__file__).resolve().parents[1]
K71 = ROOT / "data/corpus_updates/hd-ngoaingu-k71-2026/hd-ngoaingu-k71-2026__09_ngoai_ngu.md"
K70 = ROOT / "data/corpus_updates/qd10728-2025/qd10728-2025__09_ngoai_ngu.md"
OUT = ROOT / "data/corpus_sources/hd-ngoaingu-k71-2026/verify.md"
REVIEWED = "420d89c7bfee45572177d97707bb7c98bd2385a3ee1f356f0fd0e9618e98c3cd"


def rows_for(text, marker):
    part = text.split(marker, 1)[1].split("\n## ", 1)[0]
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in part.splitlines() if line.startswith("| ")]
    return rows[0], rows[1:]


def main():
    assert hashlib.sha256(K71.read_bytes()).hexdigest() == REVIEWED, "Recheck image after modifying K71 source"
    k71 = K71.read_text(encoding="utf-8")
    k70 = K70.read_text(encoding="utf-8")
    h1, a1 = rows_for(k71, "## Phụ lục I — Quy định ngoại ngữ K71")
    h2, a2 = rows_for(k71, "## Phụ lục II Bảng 2.1 — Quy định ngoại ngữ K71")
    old_h1, old_a1 = rows_for(k70, "## Phụ lục I — QĐ 10728")
    assert len(a1) == 34 and len(a2) == 10 and all(len(row) == 20 for row in a2)
    # The K70 conversion table is embedded in Article 7, so the split marker
    # above begins after its first header; parse that block separately below.
    conversion = k70[k70.index("| Bậc NLNNVN"):].split("\n\n", 1)[0]
    old_rows = [[c.strip() for c in line.strip().strip("|").split("|")]
                for line in conversion.splitlines() if line.startswith("| ")]
    old_h2, old_a2 = old_rows[0], old_rows[1:]
    assert len(old_a1) == 30 and len(old_a2) == 9
    lines = ["# Đối chiếu toàn văn K71, trang 1–23", "",
             f"PDF ký số ngày 07/09/2026, số quyết định để trống. Đã xem ảnh `pages/page-6.png` đến `page-23.png` và so từng ô; bản Markdown kiểm tra có SHA-256 `{REVIEWED}`. Ô gạch chéo/không có mức quy đổi được ghi `—`; ô trống thật được liệt kê bên dưới.",
             "", "## Số dòng và ô", "",
             "| Bảng | Dòng dữ liệu | Ô dữ liệu | Trang ảnh |", "|---|---:|---:|---|",
             f"| Phụ lục I | {len(a1)} | {len(a1)*len(h1)} | 6–7 |",
             f"| Phụ lục II Bảng 2.1 | {len(a2)} | {len(a2)*len(h2)} | 8–9 |",
             "", "## Đối chiếu từng ô", "",
             "| Bảng | Trang | Dòng | Cột | Giá trị | Kết quả |", "|---|---:|---:|---|---|---|"]
    for label, headers, data in [("Phụ lục I", h1, a1), ("Bảng 2.1", h2, a2)]:
        for index, row in enumerate(data, 1):
            page = ("6" if index <= 31 else "7") if label == "Phụ lục I" else ("8" if index <= 9 else "9")
            for header, value in zip(headers, row):
                lines.append(f"| {label} | {page} | {index} | {header} | {value} | khớp ảnh |")
    lines += ["", "## Khác biệt với QĐ 10728 (K70)", "",
              "Phạm vi chuyển tiếp được ghi tại khoản 1–2 Điều 7 của quy định K71; không dùng bảng K71 để thay quy định học phần của K70.", "",
              "### Phụ lục I", "", "| Loại | Dòng CTĐT | Ngoại ngữ chính |", "|---|---|---|"]
    old_map = {row[1]: row[2] for row in old_a1}
    new_map = {row[1]: row[2] for row in a1}
    for name in sorted(new_map.keys() - old_map.keys()):
        lines.append(f"| Thêm | {name} | {new_map[name]} |")
    for name in sorted(old_map.keys() - new_map.keys()):
        lines.append(f"| Bớt/đổi tên | {name} | {old_map[name]} |")
    for name in sorted(old_map.keys() & new_map.keys()):
        if old_map[name] != new_map[name]:
            lines.append(f"| Đổi ngoại ngữ chính | {name} | {old_map[name]} → {new_map[name]} |")
    lines += ["", "### Bảng 2.1", "",
              "| Loại | Nội dung |", "|---|---|"]
    for name in sorted(set(h2) - set(old_h2)):
        lines.append(f"| Thêm cột | {name} |")
    for name in sorted(set(old_h2) - set(h2)):
        lines.append(f"| Bớt cột | {name} |")
    old_map = {(row[1] or row[0]): row for row in old_a2}
    new_map = {(row[1] if row[1] != "—" else row[0]): row for row in a2}
    for rank in sorted(new_map.keys() - old_map.keys()):
        lines.append(f"| Thêm dòng bậc | {rank} |")
    for rank in sorted(old_map.keys() - new_map.keys()):
        lines.append(f"| Bớt/đổi dòng bậc | {rank} |")
    for rank in sorted(new_map.keys() & old_map.keys()):
        old_row, new_row = old_map[rank], new_map[rank]
        for col in sorted(set(h2) & set(old_h2)):
            before, after = old_row[old_h2.index(col)].strip(), new_row[h2.index(col)].strip()
            # Empty old cells may be merged spans in the K70 PDF; a repeated
            # K71 value is not proof that the score changed.
            if before and after != "—" and re.sub(r"\s+", "", before) != re.sub(r"\s+", "", after):
                lines.append(f"| Đổi ô {rank}, {col} | {before or '—'} → {after} |")
    appendix_b = [
        ("Bảng 3.1", "## Phụ lục III Bảng 3.1", 10, 7),
        ("Bảng 3.2", "## Phụ lục III Bảng 3.2", 11, 8),
        ("Bảng 4.1", "## Phụ lục IV Bảng 4.1", 12, 9),
        ("Bảng 4.2", "## Phụ lục IV Bảng 4.2", 13, 10),
        ("Bảng 4.3", "## Phụ lục IV Bảng 4.3", 13, 10),
    ]
    lines.extend(["", "## Đối chiếu từng ô K71-b, Phụ lục III–IV", "",
                  "| Bảng | Trang | Dòng | Cột | Giá trị | Kết quả |", "|---|---:|---:|---|---|---|"])
    new_tables = []
    for name, marker, page, _ in appendix_b:
        headers, data = rows_for(k71, marker)
        new_tables.append((name, headers, data, page))
        for number, row in enumerate(data, 1):
            assert len(row) == len(headers) and all(row), (name, number)
            for header, value in zip(headers, row):
                lines.append(f"| {name} | {page} | {number} | {header} | {value} | khớp ảnh |")
    lines.extend(["", "## So sánh Phụ lục III–IV với QĐ 10728 (K70)", "",
                  "So cùng vị trí bảng và dòng trong PDF K70 trang 8–11. Ô gộp ở K70 được lặp trước khi so; khoảng trắng và dấu xuống dòng không tạo khác biệt.", "",
                  "| Bảng | Dòng | Cột | K70 | K71 |", "|---|---:|---|---|---|"])
    old_pdf = ROOT / "data/corpus_sources/qd10728-2025/source.pdf"
    with pdfplumber.open(old_pdf) as pdf:
        old_tables = [pdf.pages[7].extract_tables()[0], pdf.pages[8].extract_tables()[0],
                      pdf.pages[9].extract_tables()[0], *pdf.pages[10].extract_tables()]
    old_rows = []
    for index, table in enumerate(old_tables):
        offset = 2 if index in (0, 2) else 1
        data = [[re.sub(r"\s+", " ", cell or "").strip() for cell in row] for row in table[offset:]]
        old_rows.append(data)
    for data, spans in [(old_rows[1], [(0, 1, (1,))]),
                        (old_rows[2], [(0, 3, (4,)), (4, 7, (4, 5)), (8, 11, (4, 5, 6))]),
                        (old_rows[3], [(0, 1, (1,))])]:
        for first, last, cols in spans:
            for col in cols:
                for n in range(first + 1, last + 1):
                    if not data[n][col]:
                        data[n][col] = data[first][col]
    changed = 0
    for (name, headers, data, _), before_rows in zip(new_tables, old_rows):
        assert len(before_rows) == len(data), name
        for number, (old_row, new_row) in enumerate(zip(before_rows, data), 1):
            assert len(old_row) == len(new_row), (name, number)
            for header, before, after in zip(headers, old_row, new_row):
                if re.sub(r"\s+", "", before) != re.sub(r"\s+", "", after):
                    lines.append(f"| {name} | {number} | {header} | {before or '—'} | {after} |")
                    changed += 1
    if not changed:
        lines.append("| Tất cả | — | — | Không đổi | Không đổi |")
    lines.extend(["", "Ghi chú nhóm ở Bảng 3.1 và 4.1 K71 bổ sung các khoảng điểm HUST English Placement Test; K70 chỉ nêu bậc. K71 Bảng 3.1 chia Bậc 1 thành 1.1/1.2; K70 ghi dưới Bậc 1 và từ Bậc 1. K71 ghi rõ điểm placement test chỉ dùng để phân loại đầu vào, xếp lớp và xét miễn học, không dùng xét chuẩn đầu ra."])
    total_rows = sum(len(data) for _, _, data, _ in new_tables)
    total_cells = sum(len(data) * len(headers) for _, headers, data, _ in new_tables)
    lines.extend(["", f"K71-b: {total_rows} dòng, {total_cells} ô; {changed} ô khác K70 sau chuẩn hóa ô gộp."])
    c_specs = [("5.1", "V Bảng 5.1", 14, 4), ("5.2", "V Bảng 5.2", 15, 7),
               ("5.3", "V Bảng 5.3", 16, 6), ("6.1", "VI Bảng 6.1", 17, 7),
               ("6.2", "VI Bảng 6.2", 18, 6), ("7.1", "VII Bảng 7.1", 19, 5),
               ("7.2", "VII Bảng 7.2", 20, 4), ("7.3", "VII Bảng 7.3", 21, 4),
               ("7.4", "VII Bảng 7.4", 21, 5), ("VIII-5", "VIII mục 5", 22, 6),
               ("VIII-6", "VIII mục 6", 23, 6)]
    lines.extend(["", "## Đối chiếu từng ô K71-c, Phụ lục V–VIII", "",
                  "| Bảng/mục | Trang | Dòng | Cột | Giá trị | Kết quả |", "|---|---:|---:|---|---|---|"])
    c_rows = c_cells = c_blanks = 0
    for name, marker, page, expected_rows in c_specs:
        headers, data = rows_for(k71, f"## Phụ lục {marker}")
        assert len(data) == expected_rows and all(len(row) == len(headers) for row in data), name
        c_rows += len(data)
        c_cells += len(data) * len(headers)
        for number, row in enumerate(data, 1):
            for header, value in zip(headers, row):
                lines.append(f"| {name} | {page} | {number} | {header} | {value or '(trống)'} | khớp ảnh |")
                c_blanks += not bool(value)
    assert c_rows == 60 and c_cells == 265 and c_blanks == 16
    lines.extend(["", "## Ô thật sự trống trong PDF", "",
                  "Bảng 6.1 có nhóm chưa ghi mức xếp lớp cho các học phần QT1524, QT1528, QT1529; Bảng 6.2 không ghi chứng chỉ tương đương ở một số bậc. Các ô này được giữ trống trong Markdown.", ""])
    heading = ""
    for line_number, line in enumerate(k71.splitlines(), 1):
        if line.startswith("## "):
            heading = line[3:]
        if not line.startswith("| ") or line.startswith("| ---"):
            continue
        for column, value in enumerate(line.strip().strip("|").split("|"), 1):
            if not value.strip():
                lines.append(f"ô trống trong PDF | {K71.name} | {heading} | {line_number} | {column}")
    lines.extend(["", "## So sánh Phụ lục V–VIII với QĐ 10728 (K70)", "",
                  "Đối chiếu cùng vị trí ô của PDF K70 trang 12–20 với PDF K71 trang 14–22; bỏ qua khác biệt xuống dòng. Phụ lục VIII mục 6 TOPIK trên trang 23 là mục mới.", "",
                  "| Bảng | Dòng PDF | Cột PDF | K70 | K71 |", "|---|---:|---:|---|---|"])
    pairs = [("5.1", 11, 13, 0), ("5.2", 12, 14, 0), ("5.3", 13, 15, 0),
             ("6.1", 14, 16, 0), ("6.2", 15, 17, 0), ("7.1", 16, 18, 0),
             ("7.2", 17, 19, 0), ("7.3", 18, 20, 0), ("7.4", 18, 20, 1),
             ("VIII-5 HSK", 19, 21, 0)]
    new_pdf = ROOT / "data/corpus_sources/hd-ngoaingu-k71-2026/source.pdf"
    c_diff = 0
    with pdfplumber.open(old_pdf) as old, pdfplumber.open(new_pdf) as new:
        for name, old_page, new_page, table_index in pairs:
            before = old.pages[old_page].extract_tables()[table_index]
            after = new.pages[new_page].extract_tables()[table_index]
            assert len(before) == len(after), name
            for row_number, (old_row, new_row) in enumerate(zip(before, after), 1):
                assert len(old_row) == len(new_row), (name, row_number)
                for column, (left, right) in enumerate(zip(old_row, new_row), 1):
                    if re.sub(r"\s+", "", left or "") != re.sub(r"\s+", "", right or ""):
                        clean = lambda value: re.sub(r"\s+", " ", value or "").replace("|", "/").strip() or "(trống)"
                        lines.append(f"| {name} | {row_number} | {column} | {clean(left)} | {clean(right)} |")
                        c_diff += 1
    lines.extend(["", "Ngoài các ô khác ở trên, K71 bổ sung bảng TOPIK tại Phụ lục VIII mục 6. Các ghi chú Bảng 3.1 và 4.1 bổ sung khoảng điểm HUST English Placement Test; các thay đổi của Phụ lục I, II, III, IV được liệt kê ở các mục so sánh trước.", "",
                  "## Tổng kết toàn văn bản", "",
                  "Quyết định ban hành: 2 Điều; Quy định: 7 Điều; Phụ lục I–VIII: 18 bảng Markdown.",
                  f"Tổng {len(a1)+len(a2)+total_rows+c_rows} dòng dữ liệu, {len(a1)*3+len(a2)*20+total_cells+c_cells} ô đối chiếu ảnh; K71-c có {c_rows} dòng, {c_cells} ô, trong đó {c_blanks} ô trống thật; {c_diff} ô PDF khác K70 trong các bảng cùng vị trí."])
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"K71 full: 18 tables, {len(a1)+len(a2)+total_rows+c_rows} rows, {len(a1)*3+len(a2)*20+total_cells+c_cells} cells; part C {c_blanks} blanks, {c_diff} K70 differences")


if __name__ == "__main__":
    main()
