"""Import ctt.hust.edu.vn bài viết 38038 "Một số lưu ý khi sinh viên đăng ký ĐATN" (one infographic image).

The page text is only its title; the content is a single embedded PNG, transcribed by hand into
data/corpus_updates/<id>/<id>.ocr.txt (blocks marked "@@ <name>"). Undated page; the image
itself mentions "Mức học phí chương trình thạc sĩ (năm học 2020-2021)" and uses the
pre-2022 "Viện …" unit names. Master's-programme content goes to topic 33_sau_dai_hoc.
"""

from pathlib import Path
import re
import sys

import tiktoken

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import UNDATED, front, load
from scripts.importers._vn_pdf import reviewed_pages, write_update

SID = "hd-luu-y-dang-ky-datn-bv38038-2026"
LABEL = "Lưu ý khi đăng ký ĐATN (CTT bài viết 38038, ảnh)"
BUDGET = 360
ENCODE = tiktoken.get_encoding("o200k_base").encode
NOTE = (UNDATED + "; nội dung là một ảnh, chép tay [đã chép tay từ ảnh trang 1]. Ảnh ghi học phí thạc sĩ "
        "\"năm học 2020-2021\" và dùng tên đơn vị \"Viện …\", cổng ctt-daotao.hust.edu.vn.")


def blocks(page: str) -> dict[str, list[str]]:
    out, name = {}, None
    for line in page.splitlines():
        if line.startswith("@@ "):
            name = line[3:].strip()
            out[name] = []
        elif name:
            out[name].append(line)
    return out


def with_blank_lines(lines: list[str]) -> str:
    """Blank line between a table and the text around it."""
    text = ""
    for i, line in enumerate(lines):
        prev = lines[i - 1] if i else ""
        if i and (line.startswith("|") != prev.startswith("|")):
            text += "\n"
        text += line + "\n"
    return text.strip()


def section(heading: str, lines: list[str]) -> str:
    return f"## {heading} — {LABEL}\n\n{with_blank_lines(lines)}\n\nGhi chú biên tập: {NOTE}"


def main():
    meta, page_lines = load(SID)
    assert page_lines == ["Một số lưu ý khi sinh viên đăng ký ĐATN"], page_lines  # the page text is only its title
    assert meta["embedded_images"] == 1
    page = reviewed_pages(SID)[1]
    assert page.startswith("[đã chép tay từ ảnh trang 1]")
    b = blocks(page)
    assert list(b) == ["so-do-dang-ky", "so-do-thac-si", "luu-y", "danh-muc-ma"]
    luu_y = b["luu-y"]
    split = next(i for i, line in enumerate(luu_y) if line.startswith("- Một số chương trình đào tạo không đào tạo bậc kỹ sư"))
    undergrad = [section("Các phương án đăng ký ở năm thứ 4: Cử nhân, Cử nhân - Thạc sĩ khoa học, Kỹ sư",
                         b["so-do-dang-ky"] + ["Một số lưu ý (trích):"] + luu_y[split:])]
    head, rows = b["danh-muc-ma"][:3], [l for l in b["danh-muc-ma"][3:] if l.startswith("|")]
    tail = [l for l in b["danh-muc-ma"][3:] if not l.startswith("|")]
    assert len(rows) == 42 and all(re.match(r"\| \d+ \| Viện ", r) for r in rows)
    parts, current = [], []
    for row in rows:
        if current and len(ENCODE("\n".join(head + current + [row] + tail))) > BUDGET:
            parts.append(current)
            current = []
        current.append(row)
    parts.append(current)
    for k, part in enumerate(parts, 1):
        first, last = part[0].split("|")[1].strip(), part[-1].split("|")[1].strip()
        undergrad.append(section(f"Mã học phần Đồ án nghiên cứu Cử nhân (8 TC), STT {first}–{last} (phần {k}/{len(parts)})",
                                 head + part + tail))
    master = [section("Chương trình Thạc sỹ sau mỗi phương án: thời gian, tín chỉ công nhận, tổng thời gian học",
                      b["so-do-thac-si"]),
              section("Học phí và hỗ trợ nghiên cứu chương trình thạc sĩ (năm học 2020-2021)",
                      ["Một số lưu ý (trích):"] + luu_y[1:split])]
    body = "\n".join(undergrad + master)
    for needle in ("CPA >=2.5", "Đạt tối thiểu TOEIC 500", "720,000 đ/1 tín chỉ", "từ 3.2 trở lên",
                   "| 42 | Viện Dệt may - Da giầy và Thời trang | TEX4962 |", "| 5.5 năm |"):
        assert needle in body, needle
    common = dict(cohorts=None, programs=None, verification="bang_tu_anh")
    write_update(SID, "06_datn_tot_nghiep", front(
        SID, meta, "Một số lưu ý khi sinh viên đăng ký ĐATN", **common,
        scope="Sơ đồ 3 phương án ở năm thứ 4 và danh mục 42 mã học phần Đồ án nghiên cứu Cử nhân (ảnh chép tay)."), undergrad)
    write_update(SID, "33_sau_dai_hoc", {**front(
        SID, meta, "Một số lưu ý khi sinh viên đăng ký ĐATN — phần chương trình thạc sĩ", **common,
        scope="Phần chương trình thạc sĩ của sơ đồ và mức học phí, hỗ trợ nghiên cứu năm học 2020-2021 (ảnh chép tay)."),
        "applies_to": {"level": ["thac_si"], "cohorts": None, "programs": None}}, master)
    print(f"{SID}: {len(undergrad)} + {len(master)} sections")


if __name__ == "__main__":
    main()
