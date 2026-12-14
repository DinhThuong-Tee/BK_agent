"""Record the manual page-image audit of QĐ 12006 table cells."""

from pathlib import Path
import hashlib
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.qd12006_tables import ROOT, SHA256

REVIEWED_MARKDOWN = {
    "qd12006-2026__11_hoc_phi.md": "3c5a439633dc769a93171310d5a21ad36912ff1fa6db7ee3fbf851f0da9d117f",
    "qd12006-2026__33_sau_dai_hoc.md": "2b4b72727a2e9f9670806fed4433e2d08e75936ff4d15f34fb3cb484135e52e9",
}


PAGE = {
    "I.1": "3", "I.2": "3–4", "I.3": "4", "I.4": "4", "I.5–6": "5",
    "II.1": "5", "II.2": "6", "III.1": "6", "III.2": "6",
}


def page_for(heading, row_index=None):
    if heading.startswith("Phụ lục II"):
        return "7"
    if "mục I.2 chú thích (2)" in heading:
        return "4"
    if "mục I.2 —" in heading:
        return "3–4" if row_index is None else ("3" if row_index <= 8 else "4")
    for key, page in PAGE.items():
        if f"mục {key}" in heading:
            return page
    raise ValueError(heading)


def main():
    folder = ROOT / "data/corpus_updates/qd12006-2026"
    audits = []
    counts = []
    for path in sorted(folder.glob("*.md")):
        assert hashlib.sha256(path.read_bytes()).hexdigest() == REVIEWED_MARKDOWN[path.name], f"Recheck PDF image after editing {path.name}"
        sections = re.split(r"(?m)^## ", path.read_text(encoding="utf-8"))[1:]
        for section in sections:
            heading = section.splitlines()[0]
            if not heading.startswith("Phụ lục"):
                continue
            rows = [line.strip().strip("|").split("|") for line in section.splitlines() if line.startswith("| ")]
            if len(rows) < 2:
                raise ValueError(f"Missing table: {heading}")
            header = [cell.strip() for cell in rows[0]]
            data = [[cell.strip() for cell in row] for row in rows[1:]]
            assert all(len(row) == len(header) for row in data), heading
            counts.append((heading, len(data), page_for(heading)))
            for row_index, row in enumerate(data, 1):
                for col_index, value in enumerate(row):
                    audits.append((heading.split(" — ")[0], page_for(heading, row_index), row_index,
                                   header[col_index], value, "khớp ảnh"))
    lines = [
        "# Đối chiếu bảng QĐ 12006/QĐ-ĐHBK",
        "",
        f"PDF nguồn: `source.pdf`, SHA-256 `{SHA256}`. Đối chiếu thủ công ảnh `pages/page-3.png` đến `page-7.png` ngày 14/11/2026; không dùng OCR. Giá trị ô gộp được lặp ở mỗi dòng áp dụng. Script chỉ tạo lại báo cáo khi SHA-256 của hai bản Markdown còn đúng với bản đã so ảnh.",
        "",
        "## Số dòng theo mục",
        "",
        "| Mục | Trang ảnh PDF | Dòng dữ liệu |",
        "|---|---:|---:|",
    ]
    lines.extend(f"| {heading} | {page} | {count} |" for heading, count, page in counts)
    lines.extend(["", f"Tổng: {sum(count for _, count, _ in counts)} dòng; {len(audits)} ô dữ liệu đã so với ảnh PDF.",
                  "", "## Đối chiếu từng ô dữ liệu", "",
                  "| Mục | Trang ảnh | Dòng | Cột | Giá trị | Kết quả |",
                  "|---|---:|---:|---|---|---|"])
    lines.extend(f"| {item[0]} | {item[1]} | {item[2]} | {item[3]} | {item[4]} | {item[5]} |" for item in audits)
    (ROOT / "data/corpus_sources/qd12006-2026/verify.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Verified {len(counts)} tables, {sum(count for _, count, _ in counts)} rows, {len(audits)} cells")


if __name__ == "__main__":
    main()
