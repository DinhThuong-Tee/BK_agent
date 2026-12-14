"""Import Quy định đánh giá kết quả rèn luyện của sinh viên (2026) with Phụ lục 1 (khung điểm).

Source: signed PDF on Google Drive (10 pages), linked from
https://ctsv.hust.edu.vn/so-tay-sv/96/huong-dan-to-chuc-danh-gia-ket-qua-ren-luyen.
The published PDF leaves the decision number blank; all page-1 digital
signatures are dated 08/09/2026. Its text layer detaches some tone marks
("luyêṇ", "đôṇ g"); they are repaired and verified by _vn_pdf.repair_vietnamese.
Tables (Điều 3 classification, Phụ lục 1 pages 8–10) were compared cell by cell
with pages/page-3.png and page-8..10.png.
"""

from pathlib import Path
import re
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import (corpus_vocabulary, load_meta, md_table, page_texts,
                                       repair_vietnamese, verify_repairs, write_update)

SID = "hd-ren-luyen-2026"
TOPIC = "13_ren_luyen"
LABEL = "Quy định đánh giá kết quả rèn luyện 2026"
FRAME_LEGEND = ("Đơn vị: điểm (thang 100). Cột Minh chứng: 'MC' là minh chứng được cấp khi tham gia hoạt động; "
                "'*' là dựa trên hệ thống quản lý hoặc thông tin từ cơ quan chức năng cung cấp; "
                "'—' là ô bảng gốc để trống (dòng nhóm tiêu chí). Tổng điểm của các tiêu chí con được cộng dồn "
                "nhưng không vượt quá mức điểm tối đa quy định của tiêu chí con đó.")


def fix(value: str) -> str:
    repaired, _ = repair_vietnamese(re.sub(r"\s+", " ", value or "").strip())
    return repaired


def classification_table(pdf):
    rows = [[fix(c) for c in row] for row in pdf.pages[2].extract_tables()[0]]
    assert rows[0] == ["TT", "Khung điểm", "Xếp loại"] and len(rows) == 6
    assert [r[2] for r in rows[1:]] == ["Xuất sắc", "Tốt", "Khá", "Trung bình", "Yếu"]
    assert [r[1] for r in rows[1:]] == ["Từ 90 đến 100 điểm", "Từ 80 đến 89 điểm", "Từ 70 đến 79 điểm",
                                        "Từ 50 đến 69 điểm", "Dưới 50 điểm"]
    return md_table(rows[0], rows[1:])


def frame_rows(pdf):
    rows = []
    for index in (7, 8, 9):
        for row in pdf.pages[index].extract_tables()[0]:
            row = [fix(c) for c in row]
            if row[0] == "STT":
                continue
            rows.append(row)
    total = rows.pop()
    assert total == ["Tổng điểm cộng tối đa", "", "", "100"], total
    # Counted on page-8..10.png: row "I" + 5 TC + 13 sub-criteria groups + 58 leaf criteria.
    assert rows[0][0] == "I" and len(rows) == 77, len(rows)
    return rows[1:]


def spot_checks(rows):
    """Cells compared against page-8..10.png (see verify.md)."""
    cell = {r[0]: r for r in rows}
    expect = {"TC1": ("", "25"), "TC2": ("", "20"), "TC3": ("", "20"), "TC4": ("", "15"), "TC5": ("", "20"),
              "1.1.3": ("MC", "4"), "2.1.5": ("MC", "6"), "2.3.1": ("*", "6"), "2.3.3": ("MC", "6"),
              "3.1.3": ("MC", "4"), "3.2.4": ("MC", "6"), "3.3.1": ("MC", "4"), "4.1.3": ("MC", "4"),
              "5.1.2": ("MC", "4"), "5.3.1": ("MC", "15"), "5.3.2": ("MC", "12"), "5.3.7": ("*", "6"),
              "5.3.8": ("*", "4")}
    for key, (mc, point) in expect.items():
        assert (cell[key][2], cell[key][3]) == (mc, point), (key, cell[key])
    assert "TOEIC 600" in cell["2.3.3"][1]
    leaves = [r for r in rows if re.fullmatch(r"\d\.\d\.\d", r[0])]
    assert len(leaves) == 58 and all(r[2] in ("MC", "*") and r[3].isdigit() for r in leaves)


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 10
        raw = "\n".join(page_texts(pdf)[:7])  # pages 1–7: decision + Điều 1–15
        table3 = classification_table(pdf)
        rows = frame_rows(pdf)
    text, changes = repair_vietnamese(raw)
    created = verify_repairs(raw, text, corpus_vocabulary())
    spot_checks(rows)

    # --- Quyết định ban hành (Điều 1–3) ---
    head, regulation = text.split("của Giám đốc Đại học Bách khoa Hà Nội)", 1)
    lead = head.split("GIÁM ĐỐC ĐẠI HỌC BÁCH KHOA HÀ NỘI", 1)[1].split("QUYẾT ĐỊNH:", 1)[0].strip()
    decision = head.split("QUYẾT ĐỊNH:", 1)[1].split("Nơi nhận:", 1)[0]
    parts = re.split(r"(?m)^Điều (\d)\. ", decision)
    assert parts[1::2] == ["1", "2", "3"]
    titles = {1: "Ban hành Quy định đánh giá kết quả rèn luyện của sinh viên Đại học Bách khoa Hà Nội",
              2: "Hiệu lực của Quyết định", 3: "Trách nhiệm thi hành Quyết định"}
    sections = []
    for number, body in zip(parts[1::2], parts[2::2]):
        body = normalize_pdf_lines(body.strip())
        if number == "1":
            body += f"\n\n**Căn cứ ban hành:** {normalize_pdf_lines(lead)}"
        sections.append(f"## Quyết định ban hành, Điều {number} — {LABEL}: {titles[int(number)]}\n\n{body}")

    # --- Quy định Điều 1–15 ---
    heads = list(re.finditer(r"(?m)^Điều (\d+)\. ([^\n]+)", regulation))
    assert [int(m[1]) for m in heads] == list(range(1, 16))
    for i, match in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(regulation)
        body = regulation[match.end():end].strip()
        if match[1] == "3":
            table_text = re.search(r"TT Khung điểm Xếp loại\n(?:\d [^\n]+\n){5}", body)
            assert table_text, "classification table text not found in Điều 3"
            before, after = body[:table_text.start()], body[table_text.end():]
            body = f"{normalize_pdf_lines(before.strip())}\n\n{table3}\n\n{normalize_pdf_lines(after.strip())}"
        else:
            body = normalize_pdf_lines(body)
        sections.append(f"## Điều {match[1]} — {LABEL}: {match[2].strip()}\n\n{body}")

    # --- Phụ lục 1: Khung đánh giá, one section per TC ---
    groups, current = [], None
    for row in rows:
        if re.fullmatch(r"TC\d", row[0]):
            current = {"tc": row[0], "title": row[1], "max": row[3], "rows": []}
            groups.append(current)
        current["rows"].append(row)
    assert [g["tc"] for g in groups] == ["TC1", "TC2", "TC3", "TC4", "TC5"]
    assert sum(int(g["max"]) for g in groups) == 100
    headers = ["STT", "Tiêu chí đánh giá rèn luyện", "Minh chứng", "Điểm"]
    # Short heading labels; the full TC title is the first row of each table.
    short = {"TC1": "chấp hành pháp luật, nội quy, quy chế", "TC2": "trách nhiệm và thái độ trong học tập",
             "TC3": "hoạt động chính trị - xã hội, văn hóa, văn nghệ, thể thao",
             "TC4": "ý thức công dân trong cộng đồng", "TC5": "cán bộ lớp, đoàn thể và thành tích được khen thưởng"}
    for group in groups:
        sections.append(
            f"## Phụ lục 1 {group['tc']} — {LABEL}: Khung điểm {short[group['tc']]} (tối đa {group['max']} điểm)\n\n"
            f"Khung đánh giá kết quả rèn luyện sinh viên (Phụ lục 1), tiêu chí điểm cộng tối đa 100 điểm; "
            f"{group['tc']} tối đa {group['max']} điểm. {FRAME_LEGEND}\n\n{md_table(headers, group['rows'])}")
    sections.append(
        f"## Phụ lục 1 tổng hợp — {LABEL}: Cơ cấu khung điểm rèn luyện và lưu ý\n\n"
        + md_table(["Tiêu chí", "Nội dung", "Điểm tối đa"],
                   [[g["tc"], re.sub(r"\s*\((?:t|T)ối đa \d+ điểm\)$", "", g["title"]), g["max"]] for g in groups]
                   + [["Tổng", "Tổng điểm cộng tối đa", "100"]])
        + "\n\nLưu ý của Phụ lục 1:\n- (*): Dựa trên hệ thống quản lý, hoặc thông tin từ cơ quan chức năng cung cấp.\n"
          "- MC: Minh chứng được cấp khi tham gia hoạt động.\n"
          "- Tổng điểm của các tiêu chí con được cộng dồn nhưng không vượt quá mức điểm tối đa quy định của tiêu chí con đó.")

    front = {
        "source_id": SID,
        "title": "Quy định đánh giá kết quả rèn luyện của sinh viên Đại học Bách khoa Hà Nội",
        "doc_type": "quy_dinh",
        "decision_number": None,
        "issued_on": "2026-09-08",
        "effective_from": "ngày ký",
        "supersedes": ["Các quy định trước đây về tổ chức đánh giá kết quả rèn luyện của sinh viên Đại học Bách khoa Hà Nội (Điều 15)"],
        "validity": "hien_hanh",
        "applies_to": {"level": ["dai_hoc"],
                       "cohorts": "tất cả các khóa đang học",
                       "programs": "đại học hình thức chính quy văn bằng thứ nhất (Điều 1)"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "bang_tu_anh",
        "scope": "Toàn văn 10 trang: Quyết định ban hành Điều 1–3, Quy định Điều 1–15 và Phụ lục 1 khung đánh giá (TC1–TC5).",
    }
    write_update(SID, TOPIC, front, sections)
    print(f"{SID}: 15 articles, Phụ lục 1 {len(rows)} rows in {len(groups)} groups; "
          f"{len(changes)} repaired syllables; words created by repair: {created}")


if __name__ == "__main__":
    main()
