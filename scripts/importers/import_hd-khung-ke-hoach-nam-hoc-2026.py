"""Import "Phụ lục Khung kế hoạch năm học 2026-2027" (one A3 landscape page, text layer).

PDF on Google Drive linked from CTSV handbook article 77. The decision number/date are blank
("Kèm theo Quyết định số…/QĐ–ĐHBK ngày tháng năm 2026"). The page is a week-by-week calendar:
week, first day, milestones (undergraduate, left; postgraduate, right) and an activity code per
cohort. Cell text comes from the PDF table grid with merged cells resolved (_pdf_tables /
resolve_merged). In the K71 group columns the QPAN block is a 3-week yellow box with "QPAN"
printed once; an empty cell filled yellow (1, 1, 0) is written "QPAN" — the colour is the
document's own encoding (legend: QPAN = Giáo dục Quốc phòng & An ninh, shown yellow).
Postgraduate per-cohort codes are not imported (milestones only, topic 33).
"""

from pathlib import Path
import re
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._pdf_tables import _k68, md
from scripts.importers._vn_pdf import load_meta, write_update

SID = "hd-khung-ke-hoach-nam-hoc-2026"
LABEL = "Khung kế hoạch năm học 2026-2027"
YELLOW = (1.0, 1.0, 0.0)
COHORTS = ["K71 nhóm 1", "K71 nhóm 2", "K71 nhóm 3", "K71 nhóm 4", "K71 nhóm 5", "K71 nhóm 6", "K69, K70", "K68", "K66, K67 (KS chuyên sâu)"]
NOTE_CODES = ("Ký hiệu: H = tuần học kỳ chính; T = thi giữa kỳ và kết thúc HP; H/T = học/thi; QPAN = Giáo dục Quốc phòng & An ninh; "
              "D = dự trữ; ĐATN = đồ án tốt nghiệp; T/ĐATN = thi/đồ án tốt nghiệp; BVTN = bảo vệ tốt nghiệp; TTKT = thực tập kỹ thuật; "
              "TTKS = thực tập kỹ sư (bảng ký hiệu cuối trang). \"—\" = ô trống trên bản gốc.")


def fill(page, box):
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    hits = [r for r in page.rects if r.get("fill") and r["x0"] <= x <= r["x1"] and r["top"] <= y <= r["bottom"]]
    return tuple(hits[-1]["non_stroking_color"]) if hits and isinstance(hits[-1]["non_stroking_color"], (tuple, list)) else None


def cell(text):
    return re.sub(r"\s+", " ", text or "").strip()


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        page = pdf.pages[0]
        table = page.find_tables()[0]
        rows, _ = _k68.resolve_merged(table)
        boxes = [r.cells for r in table.rows]
        page_text = page.extract_text()
        legend = max((x for x in page.extract_words() if x["text"] == "QPAN"), key=lambda x: x["top"])
        assert fill(page, (legend["x0"], legend["top"], legend["x1"], legend["bottom"])) == YELLOW  # legend colour
        # Column x-ranges from the narrowest real cell of each grid column (cells inside a merged block
        # have no box of their own; their colour is read at the column/row centre instead).
        xs = {}
        for j in range(4, 13):
            spans = [b[j] for b in boxes if b[j] is not None]
            xs[j] = min(spans, key=lambda s: s[2] - s[0])
        weeks = []
        for r, b in zip(rows, boxes):
            r = [cell(c) for c in r]
            if not (re.fullmatch(r"\d{1,2}", r[0]) and re.fullmatch(r"\d{1,2}/\d{1,2}/\d{2}", r[1])):
                continue
            row_box = b[1]  # the date cell gives the row's vertical extent
            codes, colours = [], []
            for j in range(4, 13):
                probe = b[j] if b[j] is not None else (xs[j][0], row_box[1], xs[j][2], row_box[3])
                codes.append(r[j])
                colours.append(fill(page, probe))
            weeks.append({"week": r[0], "date": r[1], "ug": r[2], "codes": codes, "colours": colours, "pg": r[27],
                          "check": (r[28], r[29])})
    assert len(weeks) == 53, len(weeks)
    # A coloured block (3-week yellow QPAN box, orange summer blocks) prints its label in one cell only:
    # an empty cell takes the label found in the run of same-coloured cells above/below it in its column.
    for j in range(9):
        for i, w in enumerate(weeks):
            colour = w["colours"][j]
            if w["codes"][j] or colour is None:
                continue
            k, label = i, ""
            run = []
            while k >= 0 and weeks[k]["colours"][j] == colour:
                run.append(k)
                k -= 1
            k = i + 1
            while k < len(weeks) and weeks[k]["colours"][j] == colour:
                run.append(k)
                k += 1
            labels = {weeks[k]["codes"][j] for k in run if weeks[k]["codes"][j]}
            if len(labels) == 1:
                w["filled"] = w.get("filled", {}) | {j: labels.pop()}
            elif not labels and colour == YELLOW and j < 6:
                # Run cut off from its label by the Tết weeks: the legend cell "QPAN" has this same
                # yellow fill (checked in main), so a blank yellow K71 cell is QPAN.
                w["filled"] = w.get("filled", {}) | {j: "QPAN"}
    for w in weeks:
        for j, value in w.get("filled", {}).items():
            w["codes"][j] = value
    for w in weeks:
        assert w["check"] == (w["date"], w["week"]), w  # right-hand date/week columns repeat the left ones
    assert weeks[0]["date"] == "31/8/26" and weeks[-1]["date"] == "30/8/27"
    # Summer/Tết blocks merge across columns; keep the printed label once per cell.
    sections = []
    ug = [[w["week"], w["date"], w["ug"]] for w in weeks if w["ug"]]
    sections.append(f"## Các mốc thời gian và hoạt động quan trọng bậc đại học theo tuần — {LABEL}\n\n"
                    + md(["Tuần", "Ngày đầu tuần", "Mốc thời gian và hoạt động quan trọng"], ug)
                    + "\n\nGhi chú biên tập: hai dòng cuối bảng (tuần 1 ngày 23/8/27, tuần 2 ngày 30/8/27) là đầu năm học "
                      "2027-2028 (dự kiến), như bản gốc ghi.\n\nNguồn bảng: trang PDF 1 (cột trái).")
    code_rows = [[w["week"], w["date"]] + [c or "—" for c in w["codes"]] for w in weeks]
    for a, b in ((0, 18), (18, 36), (36, 53)):
        part = code_rows[a:b]
        sections.append(f"## Lịch học, thi, QPAN theo tuần của từng khóa (tuần {part[0][0]}, {part[0][1]} – tuần {part[-1][0]}, {part[-1][1]}) — {LABEL}\n\n"
                        + md(["Tuần", "Ngày đầu tuần"] + COHORTS, part) + "\n\n" + NOTE_CODES
                        + "\n\nNguồn bảng: trang PDF 1; ô K71 trống được tô vàng ghi \"QPAN\" theo màu của bản gốc.")
    qpan = []
    for g in range(6):
        hits = [w for w in weeks if w["codes"][g] == "QPAN"]
        runs, current = [], []
        for w in hits:
            if current and int(w["week"]) != int(current[-1]["week"]) + 1:
                runs.append(current)
                current = []
            current.append(w)
        if current:
            runs.append(current)
        qpan.append([f"K71 nhóm {g + 1}", "; ".join(
            (f"tuần {r[0]['week']}–{r[-1]['week']}" if len(r) > 1 else f"tuần {r[0]['week']}") + f" (từ {r[0]['date']})"
            for r in runs)])
    sections.append(f"## Lịch học Giáo dục Quốc phòng & An ninh (QPAN) của K71 theo nhóm — {LABEL}\n\n"
                    "Tổng hợp từ cột K71 nhóm 1–6 của bảng theo tuần (khối ô vàng QPAN; tuần 23–24 nghỉ Tết không tính).\n\n"
                    + md(["Nhóm", "Các tuần học QPAN"], qpan)
                    + "\n\nChú ý đối với K71 (chú thích dưới bảng): Mỗi kỳ chính gồm 15 tuần học trực tiếp và 1,5 tuần trực tuyến; "
                      "không có học kỳ hè. GV chủ động lên lịch và đăng ký dạy trực tuyến trên eHUST")
    holidays = [["1/1/2027", "Tết Dương lịch"], ["1/2-14/2", "Tết Nguyên đán"], ["26/4", "Giỗ tổ Hùng Vương"],
                ["30/4-1/5", "GP miền Nam và QT lao động"], ["2/9", "Quốc khánh"], ["24/11", "Ngày Văn hóa Việt Nam"]]
    grad = [["2025.3", "27/9/2026", "Từ 7/11/2026", "24-25/4/2027"], ["2026.1", "7/3/2027", "Từ 24/4/2027", "24-25/4/2027"],
            ["2026.2", "18/7/2027", "Từ 9/9/2027", "18-19/9/2027"]]
    fees = [["2026.1", "21/9 - 4/10/2026", "16/11 - 29/11/2026"], ["2026.2", "22/2 - 7/3/2027", "10/5 - 23/5/2027"],
            ["2026.3", "12/7 - 18/7/2027", "12/7 - 18/7/2027"]]
    for value in [x for r in holidays + grad + fees for x in r]:
        assert value in page_text, value
    sections.append(f"## Đợt xét tốt nghiệp đại học, nhận bằng và lịch phát bằng — {LABEL}\n\n"
                    + md(["Đợt xét", "Hạn đăng ký xét TN và Hạn xét điểm ngoại ngữ TN", "Nhận bằng TN", "Tổ chức phát bằng TN (dự kiến)"], grad)
                    + "\n\nÔ \"24-25/4/2027\" là một ô gộp cho hai đợt 2025.3 và 2026.1 — lặp lại trên mỗi dòng.\n\nNguồn bảng: trang PDF 1 (cuối trang).")
    sections.append(f"## Kế hoạch thu học phí năm học 2026-2027 (mỗi học kỳ thu theo 2 đợt) — {LABEL}\n\n"
                    + md(["HK", "Đợt 1", "Đợt 2"], fees)
                    + "\n\nHọc kỳ 2026.3 chỉ ghi một khoảng \"12/7 - 18/7/2027\" trong ô gộp hai cột Đợt 1, Đợt 2 — lặp lại ở cả hai cột.\n\n"
                      "Nguồn bảng: trang PDF 1 (cuối trang).")
    sections.append(f"## Các ngày nghỉ lễ năm học 2026-2027 — {LABEL}\n\n" + md(["Ngày", "Ngày lễ"], holidays)
                    + "\n\nGhi chú biên tập: trong bảng theo tuần, tuần 23 (1/2/27) và tuần 24 (8/2/27) ghi \"Nghỉ Tết Nguyên đán\" "
                      "và \"TẾT NGUYÊN ĐÁN ĐINH MÙI\".\n\nNguồn bảng: trang PDF 1 (cuối trang).")
    for needle in ("Hạn rút học phần HK1", "Tuần học đầu HK2 (2026.2)", "ĐK lớp HK2"):
        assert any(needle in w["ug"] for w in weeks), needle
    pg_rows = [[w["week"], w["date"], w["pg"]] for w in weeks if w["pg"]]
    pg_section = (f"## Mốc thời gian sau đại học (thạc sĩ, tiến sĩ) theo tuần — {LABEL}\n\n"
                  + md(["Tuần", "Ngày đầu tuần", "Mốc thời gian và hoạt động quan trọng"], pg_rows)
                  + "\n\nChi chú: Học viên cao học làm thủ tục gia hạn trước khi hết thời gian học tập chuẩn. "
                    "Ghi chú: NCS nộp báo cáo định kỳ 6 tháng tại Ban Đào tạo\n\nNguồn bảng: trang PDF 1 (cột phải). "
                    "Mã hoạt động theo từng khóa thạc sĩ, tiến sĩ trên bản gốc không nhập.")
    for note in ("Chi chú: Học viên cao học làm thủ tục gia hạn", "Ghi chú: NCS nộp báo cáo định kỳ 6 tháng tại Ban Đào tạo",
                 "Chú ý đối với K71: Mỗi kỳ chính gồm 15 tuần học trực tiếp"):
        assert note in " ".join(page_text.split()), note
    front = {
        "source_id": SID,
        "title": "Phụ lục Khung kế hoạch năm học 2026-2027",
        "doc_type": "quyet_dinh",
        "decision_number": None,
        "issued_on": None,
        "effective_from": "năm học 2026-2027 (từ 31/8/2026)",
        "supersedes": [],
        "validity": "hien_hanh",
        "applies_to": {"level": ["dai_hoc", "kscs"], "cohorts": "K66–K71", "programs": None},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "bang_tu_anh",
        "scope": "Bảng tuần 1–53 (mốc đại học, mã hoạt động theo khóa), lịch QPAN K71, xét tốt nghiệp, thu học phí, ngày lễ.",
    }
    write_update(SID, "15_ke_hoach", front, sections)
    write_update(SID, "33_sau_dai_hoc", {**front, "applies_to": {"level": ["thac_si", "tien_si"], "cohorts": None, "programs": None},
                                          "scope": "Cột mốc thời gian sau đại học tuần 1–53 và ghi chú cho học viên, NCS."}, [pg_section])
    print(f"{SID}: {len(sections)} + 1 sections, {len(weeks)} weeks")


if __name__ == "__main__":
    main()
