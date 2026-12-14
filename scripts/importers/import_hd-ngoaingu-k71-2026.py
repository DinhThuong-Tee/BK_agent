"""Import the signed K71 foreign-language regulation and Appendices I–VIII."""

import hashlib
import json
from pathlib import Path
import re
import sys

import pdfplumber
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.corpus_builder_v4 import normalize_pdf_lines

SID = "hd-ngoaingu-k71-2026"
FOLDER = ROOT / "data/corpus_sources" / SID
OUT = ROOT / "data/corpus_updates" / SID / f"{SID}__09_ngoai_ngu.md"
LABEL = "Quy định ngoại ngữ K71 (2026)"
HEADERS = ["Bậc cơ sở NLNNVN", "Phân bậc", "CEFR", "VSTEP", "APTIS ESOL",
           "IELTS Academic", "PEIC", "PTE Academic", "VEPT", "LanguageCert Academic",
           "Oxford Test of English (OTE)", "Linguaskill", "Cambridge Assessment English",
           "Cambridge English Tests", "TOEIC Nghe", "TOEIC Đọc", "TOEIC Nói",
           "TOEIC Viết", "TOEFL iBT", "TOEFL ITP"]


def md_table(headers, rows):
    assert all(len(row) == len(headers) for row in rows)
    def line(cells):
        return "| " + " | ".join(str(cell).replace("\n", " ").replace("|", "/").strip() for cell in cells) + " |"
    return "\n".join([line(headers), "|" + "---|" * len(headers)] + [line(row) for row in rows])


def sections_for_articles(pdf):
    result = []
    for pages, kind, count in [([0, 1], "Quyết định", 2), ([2, 3, 4], "Quy định", 7)]:
        text = "\n".join(pdf.pages[i].extract_text() or "" for i in pages)
        matches = list(re.finditer(r"(?m)^Điều (\d+)\. ([^\n]+)", text))
        assert [int(match[1]) for match in matches] == list(range(1, count + 1)), kind
        lead = text[:matches[0].start()]
        if kind == "Quyết định":
            lead = lead.split("GIÁM ĐỐC ĐẠI HỌC BÁCH KHOA HÀ NỘI", 1)[1]
        else:
            lead = lead.split("QUY ĐỊNH", 1)[1]
        lead = re.sub(r"(?m)^\s*[1-5]\s*$", "", lead).strip()
        for i, match in enumerate(matches):
            body = text[match.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)]
            if kind == "Quy định" and i == count - 1:
                body = body.split("Phụ lục I", 1)[0]
            if kind == "Quyết định" and i == count - 1:
                body = body.split("Nơi nhận:", 1)[0]
            body = re.sub(r"(?m)^\s*[1-5]\s*$", "", body).strip()
            body = normalize_pdf_lines(body)
            heading = f"Điều {match[1]} — {LABEL}: {match[2].strip()}"
            if kind == "Quyết định":
                titles = {
                    1: "Ban hành Quy định về phân loại trình độ đầu vào, chương trình ngoại ngữ cơ bản và chuẩn ngoại ngữ yêu cầu đối với sinh viên đại học hình thức chính quy",
                    2: "Trách nhiệm thi hành Quyết định",
                }
                heading = f"Quyết định ban hành, Điều {match[1]} — {LABEL}: {titles[int(match[1])]}"
                body = normalize_pdf_lines(match[2] + " " + body)
            if i == 0:
                body = f"**Lời dẫn và căn cứ ban hành trong PDF:** {normalize_pdf_lines(lead)}\n\n{body}"
            result.append(f"## {heading}\n\n{body}")
    return result


def appendix_i(pdf):
    tables = [pdf.pages[i].extract_tables()[0] for i in (5, 6)]
    rows, group = [], ""
    for table in tables:
        assert len(table[0]) == 2
        for name, language in table[1:]:
            name = re.sub(r"^(?:\d+\.|-)\s*", "", name).strip()
            if language is None:
                group = name
                continue
            category = name if name.startswith(("Các CTĐT tài năng", "Các CTĐT Việt-Pháp PFIEV")) else group
            rows.append((category, name, language.replace("\n", " ")))
    assert len(rows) == 34
    body = ("<!-- applies_to: level=dai_hoc; cohorts=K71 trở đi; programs=đại học chính quy -->\n\n"
            "Phạm vi: sinh viên đại học chính quy từ khóa 71 theo Điều 7.\n\n"
            + md_table(["Nhóm CTĐT", "Chương trình", "Ngoại ngữ chính"], rows))
    return f"## Phụ lục I — {LABEL}: Danh mục CTĐT và ngoại ngữ chính yêu cầu\n\n{body}", rows


def appendix_ii(pdf):
    first = pdf.pages[7].extract_tables()[0]
    last = pdf.pages[8].extract_tables()[0]
    assert len(first) == 11 and len(first[0]) == 20 and len(last) == 3
    rows = [[re.sub(r"\s+", " ", cell or "").strip() for cell in row] for row in first[2:]]
    # The continuation page omits the empty "Phân bậc" column for Bậc 6.
    final = [re.sub(r"\s+", " ", cell or "").strip() for cell in last[2]]
    assert len(final) == 19 and final[0] == "Bậc 6"
    final.insert(1, "")
    rows.append(final)
    # Only actual merged printed cells are propagated; crossed-out/empty cells
    # remain blank and are rendered as an em dash below.
    for indices, columns in [((0, 1), (0, 2, 4, 6)), ((2, 3, 4), (0, 2, 4, 6, 12, 13)),
                             ((5, 6), (0, 2, 4, 6, 12)), ((3, 4), (5,))]:
        for column in columns:
            value = rows[indices[0]][column]
            if value:
                for index in indices[1:]:
                    if not rows[index][column]:
                        rows[index][column] = value
    # KET(120÷139) spans Bậc 2.1–2.3 in the image.
    for index in (3, 4):
        rows[index][13] = rows[2][13]
    rows = [[cell or "—" for cell in row] for row in rows]
    assert len(rows) == 10 and all(len(row) == 20 for row in rows)
    page9 = pdf.pages[8].extract_text() or ""
    notes = page9.split("Ghi chú:", 1)[1].strip()
    notes = normalize_pdf_lines("Ghi chú:\n" + notes)
    body = ("<!-- applies_to: level=dai_hoc; cohorts=tất cả các khóa theo khoản 1 Điều 7, với chứng chỉ cấp từ ngày hiệu lực; programs=đại học chính quy -->\n\n"
            "Phạm vi quy đổi: Điều 7 khoản 1; ô gạch chéo hoặc không có giá trị được ghi '—', không nội suy điểm.\n\n"
            + md_table(HEADERS, rows) + "\n\n" + notes)
    return f"## Phụ lục II Bảng 2.1 — {LABEL}: Quy đổi tương đương chứng chỉ tiếng Anh\n\n{body}", rows


def clean_table(table):
    return [[re.sub(r"\s+", " ", cell or "").strip() for cell in row] for row in table]


def repeat_merged(rows, first, last, columns):
    for column in columns:
        value = rows[first][column]
        assert value, (first, column)
        for index in range(first + 1, last + 1):
            assert not rows[index][column], (index, column)
            rows[index][column] = value


def appendix_iii(pdf):
    table31 = clean_table(pdf.pages[9].extract_tables()[0])
    assert len(table31) == 7 and len(table31[0]) == 10
    headers31 = ["TT", "Mã học phần", "Tên học phần", "Thời lượng"] + [f"Nhóm {n}" for n in range(1, 7)]
    rows31 = table31[2:]
    assert [row[1] for row in rows31] == [f"FL113{n}" for n in range(1, 6)]
    notes31 = normalize_pdf_lines("Ghi chú:\n" + (pdf.pages[9].extract_text() or "").split("Ghi chú:", 1)[1])
    body31 = ("<!-- applies_to: level=dai_hoc; cohorts=K71 trở đi; programs=CTĐT chuẩn và CTĐT tài năng có chuẩn đầu ra tiếng Anh -->\n\n"
              + md_table(headers31, rows31) + "\n\n" + notes31)
    section31 = f"## Phụ lục III Bảng 3.1 — {LABEL}: Học phần tiếng Anh cơ bản và điều kiện miễn học của CTĐT chuẩn, tài năng\n\n{body31}"

    table32 = clean_table(pdf.pages[10].extract_tables()[0])
    assert len(table32) == 8 and len(table32[0]) == 2
    rows32 = table32[1:]
    repeat_merged(rows32, 0, 1, (1,))
    body32 = ("<!-- applies_to: level=dai_hoc; cohorts=K71 trở đi; programs=CTĐT chuẩn và CTĐT tài năng tích hợp Cử nhân – Thạc sĩ -->\n\n"
              + md_table(["Hạng mục", "Yêu cầu"], rows32))
    section32 = f"## Phụ lục III Bảng 3.2 — {LABEL}: Yêu cầu theo học kỳ và chuẩn ngoại ngữ đầu ra\n\n{body32}"
    return [section31, section32], [(headers31, rows31, 10), (["Hạng mục", "Yêu cầu"], rows32, 11)]


def appendix_iv(pdf):
    table41 = clean_table(pdf.pages[11].extract_tables()[0])
    assert len(table41) == 14 and len(table41[0]) == 8
    headers41 = ["TT", "Mã học phần", "Tên học phần", "Thời lượng"] + [f"Nhóm {n}" for n in range(1, 5)]
    rows41 = table41[2:]
    assert [row[1] for row in rows41] == [f"FL12{n}{m}" for n in range(1, 4) for m in range(1, 5)]
    for first, last, columns in [(0, 3, (4,)), (4, 7, (4, 5)), (8, 11, (4, 5, 6))]:
        repeat_merged(rows41, first, last, columns)
    page12 = pdf.pages[11].extract_text() or ""
    page13 = pdf.pages[12].extract_text() or ""
    notes41 = normalize_pdf_lines("Ghi chú:\n" + page12.split("Ghi chú:", 1)[1] + "\n" + page13.split("Bảng 4.2", 1)[0].split("\n", 1)[1])
    body41 = ("<!-- applies_to: level=dai_hoc; cohorts=K71 trở đi; programs=CTĐT tiên tiến Elitech tăng cường ngoại ngữ và hợp tác quốc tế có ngoại ngữ chính là tiếng Anh, trừ TROY -->\n\n"
              "Không áp dụng với CTĐT hợp tác với Đại học TROY, Hoa Kỳ.\n\n"
              + md_table(headers41, rows41) + "\n\n" + notes41)
    section41 = f"## Phụ lục IV Bảng 4.1 — {LABEL}: Học phần tiếng Anh cơ bản và điều kiện miễn học của CTĐT Elitech, hợp tác quốc tế\n\n{body41}"

    tables13 = pdf.pages[12].extract_tables()
    assert len(tables13) == 2
    table42 = clean_table(tables13[0])
    assert len(table42) == 5 and len(table42[0]) == 2
    rows42 = table42[1:]
    repeat_merged(rows42, 0, 1, (1,))
    body42 = ("<!-- applies_to: level=dai_hoc; cohorts=K71 trở đi; programs=CTĐT tiên tiến Elitech tăng cường ngoại ngữ và hợp tác quốc tế có ngoại ngữ chính là tiếng Anh, trừ TROY -->\n\n"
              "Không áp dụng với CTĐT hợp tác với Đại học TROY, Hoa Kỳ.\n\n"
              + md_table(["Hạng mục", "Yêu cầu"], rows42))
    section42 = f"## Phụ lục IV Bảng 4.2 — {LABEL}: Yêu cầu theo học kỳ và chuẩn ngoại ngữ đầu ra\n\n{body42}"

    table43 = clean_table(tables13[1])
    assert len(table43) == 2 and len(table43[0]) == 2
    rows43 = table43[1:]
    body43 = ("<!-- applies_to: level=dai_hoc; cohorts=K71 trở đi; programs=CTĐT hợp tác với Đại học TROY, Hoa Kỳ -->\n\n"
              + md_table(["Hạng mục", "Yêu cầu trình độ ngoại ngữ tối thiểu"], rows43))
    section43 = f"## Phụ lục IV Bảng 4.3 — {LABEL}: Yêu cầu chuẩn tiếng Anh CTĐT hợp tác với Đại học TROY, Hoa Kỳ\n\n{body43}"
    return [section41, section42, section43], [(headers41, rows41, 12), (["Hạng mục", "Yêu cầu"], rows42, 13),
                                              (["Hạng mục", "Yêu cầu trình độ ngoại ngữ tối thiểu"], rows43, 13)]


def table_section(appendix, number, title, programs, headers, rows, notes=""):
    # Semicolons delimit metadata fields in corpus_builder_v4, so programme
    # names in a single field must be separated with commas.
    scope = f"<!-- applies_to: level=dai_hoc; cohorts=K71 trở đi; programs={programs.replace('; ', ', ')} -->"
    body = scope + "\n\n" + md_table(headers, rows)
    if notes:
        body += "\n\n" + notes.strip()
    return f"## Phụ lục {appendix} Bảng {number} — {LABEL}: {title}\n\n{body}"


def appendix_v(pdf):
    programs = "Các CTĐT Việt-Pháp PFIEV (mã tuyển sinh: EE-EP, TE-EP); Công nghệ thông tin Việt-Pháp"
    raw51 = clean_table(pdf.pages[13].extract_tables()[0])
    assert len(raw51) == 6 and len(raw51[0]) == 7
    h51 = ["TT", "Mã học phần", "Tên học phần", "Thời lượng", "Nhóm 1", "Nhóm 2", "Nhóm 3"]
    r51 = raw51[2:]
    assert [r[1] for r in r51] == ["FL1801", "FL1802", "FL1803", "FL1804"]
    notes51 = "Ghi chú: " + (pdf.pages[13].extract_text() or "").split("Ghi chú:", 1)[1]
    s51 = table_section("V", "5.1", "Học phần tiếng Pháp và điều kiện miễn học của CTĐT Việt-Pháp PFIEV, CNTT Việt-Pháp", programs, h51, r51, normalize_pdf_lines(notes51))

    raw52 = clean_table(pdf.pages[14].extract_tables()[0])
    assert len(raw52) == 8 and len(raw52[0]) == 3
    h52 = ["Hạng mục", "Yêu cầu với CTĐT Việt-Pháp PFIEV", "Yêu cầu với CTĐT CNTT Việt-Pháp"]
    r52 = raw52[1:]
    # The first five requirements span both programme columns; the first
    # requirement also spans the first two semester rows.
    repeat_merged(r52, 0, 1, (1,))
    for row in r52[:5]:
        assert row[1] and not row[2]
        row[2] = row[1]
    s52 = table_section("V", "5.2", "Yêu cầu tiếng Pháp theo học kỳ và chuẩn đầu ra của CTĐT Việt-Pháp PFIEV, CNTT Việt-Pháp", programs, h52, r52)

    raw53 = clean_table(pdf.pages[15].extract_tables()[0])
    assert len(raw53) == 8 and len(raw53[0]) == 4
    h53 = ["DELF", "Chứng chỉ TCF", "TCF 4 kỹ năng: điểm trắc nghiệm (Nghe - Đọc & Kiến thức ngôn ngữ)", "TCF 4 kỹ năng: điểm diễn đạt Nói & Viết"]
    r53 = raw53[2:]
    assert [r[0] for r in r53] == [f"DELF {level}" for level in ("A1", "A2", "B1", "B2", "C1", "C2")]
    notes53 = (pdf.pages[15].extract_text() or "").split("Ghi chú:", 1)[1]
    s53 = table_section("V", "5.3", "Quy đổi văn bằng DELF và chứng chỉ tiếng Pháp TCF cho CTĐT Việt-Pháp PFIEV, CNTT Việt-Pháp", programs, h53, r53, "Ghi chú: " + normalize_pdf_lines(notes53))
    return [s51, s52, s53], [("5.1", h51, r51, 14), ("5.2", h52, r52, 15), ("5.3", h53, r53, 16)]


def appendix_vi(pdf):
    programs = "Điện tử - Viễn thông (Đại học Leibniz Hannover, Đức); Cơ điện tử (Đại học Leibniz Hannover, Đức)"
    raw61 = clean_table(pdf.pages[16].extract_tables()[0])
    assert len(raw61) == 10 and len(raw61[0]) == 9
    h61 = ["TT", "Mã học phần", "Tên học phần", "Thời lượng"] + [f"Nhóm {n}" for n in range(1, 6)]
    r61 = raw61[2:9]
    assert [r[1].split()[0] for r in r61] == ["FLG1001", "FLG1002", "FLG1003", "FLG1004", "QT1524", "QT1528", "QT1529"]
    graduation = clean_table([raw61[9]])[0][4]
    notes61 = "Ghi chú: " + (pdf.pages[16].extract_text() or "").split("Ghi chú:", 1)[1]
    footnotes61 = re.sub(r"^\s*2\s*\n", "", (pdf.pages[17].extract_text() or "").split("Bảng 6.2", 1)[0])
    s61 = table_section("VI", "6.1", "Học phần tiếng Đức, điều kiện miễn học và chuẩn đầu ra của CTĐT liên kết Đại học Leibniz Hannover", programs, h61, r61,
                        "**Chuẩn đầu ra khi xét tốt nghiệp:** " + graduation + "\n\n" + normalize_pdf_lines(notes61 + "\n" + footnotes61))

    raw62 = clean_table(pdf.pages[17].extract_tables()[0])
    assert len(raw62) == 7 and len(raw62[0]) == 4
    h62 = ["Goethe-Zertifikat", "TestDaF", "DSD", "TELC/ ÖSD/ HUSTGC"]
    r62 = raw62[1:]
    repeat_merged(r62, 1, 2, (2,))
    repeat_merged(r62, 3, 4, (2,))
    s62 = table_section("VI", "6.2", "Quy đổi chứng chỉ tiếng Đức Goethe-Zertifikat, TestDaF, DSD, TELC/ÖSD/HUSTGC cho CTĐT liên kết Đại học Leibniz Hannover", programs, h62, r62)
    return [s61, s62], [("6.1", h61, r61, 17), ("6.2", h62, r62, 18)]


def appendix_vii(pdf):
    p71 = "Cơ điện tử (ĐH Nagaoka, Nhật Bản)"
    raw71 = clean_table(pdf.pages[18].extract_tables()[0])
    assert len(raw71) == 8 and len(raw71[0]) == 3
    h71 = ["Học kỳ", "Hướng học chuyển tiếp tại trường ĐH đối tác Nhật Bản", "Không học chuyển tiếp"]
    common = raw71[1][1]
    assert not raw71[1][2]
    note_before_2 = raw71[2][0]
    r71 = [raw71[1], *raw71[3:7]]
    r71[0][2] = common
    graduation71 = raw71[7][2]
    assert raw71[7][0].startswith("Chuẩn đầu ra") and not raw71[7][1]
    s71 = table_section("VII", "7.1", "Học phần tiếng Nhật và chuẩn đầu ra CTĐT Cơ điện tử hợp tác ĐH Nagaoka", p71, h71, r71,
                        "**Trước học kỳ 2:** " + note_before_2 + "\n\n**Chuẩn đầu ra khi xét tốt nghiệp, cột không học chuyển tiếp:** " + graduation71)

    p72 = "Hệ thống nhúng thông minh và IoT"
    raw72 = clean_table(pdf.pages[19].extract_tables()[0])
    assert len(raw72) == 7 and len(raw72[0]) == 8
    h72 = ["TT", "Mã học phần", "Tên học phần", "Thời lượng"] + [f"Nhóm {n}" for n in range(1, 5)]
    r72 = raw72[2:6]
    graduation72 = raw72[6][3]
    notes72 = "Ghi chú: " + (pdf.pages[19].extract_text() or "").split("Ghi chú:", 1)[1]
    s72 = table_section("VII", "7.2", "Học phần tiếng Nhật và chuẩn đầu ra CTĐT Hệ thống nhúng thông minh và IoT", p72, h72, r72,
                        "**Chuẩn đầu ra khi xét tốt nghiệp:** " + graduation72 + "\n\n" + normalize_pdf_lines(notes72))

    p73 = "Công nghệ thông tin Việt-Nhật"
    raw73 = clean_table(pdf.pages[20].extract_tables()[0])
    assert len(raw73) == 7 and len(raw73[0]) == 6
    h73 = ["TT", "Mã học phần", "Tên học phần", "Thời lượng", "Nhóm 1", "Nhóm 2"]
    r73 = raw73[2:6]
    graduation73 = raw73[6][3]
    notes73 = "Ghi chú: " + (pdf.pages[20].extract_text() or "").split("Ghi chú:", 1)[1].split("Bảng 7.4", 1)[0]
    s73 = table_section("VII", "7.3", "Học phần tiếng Nhật và chuẩn đầu ra CTĐT Công nghệ thông tin Việt-Nhật", p73, h73, r73,
                        "**Chuẩn đầu ra khi xét tốt nghiệp:** " + graduation73 + "\n\n" + normalize_pdf_lines(notes73))

    raw74 = clean_table(pdf.pages[20].extract_tables()[1])
    assert len(raw74) == 2 and len(raw74[0]) == 6
    h74 = ["JLPT", "Bậc trình độ theo KNLNNVN"]
    r74 = [[raw74[0][n], raw74[1][n]] for n in range(1, 6)]
    p74 = "; ".join((p71, p72, p73))
    s74 = table_section("VII", "7.4", "Xếp bậc chứng chỉ tiếng Nhật JLPT cho CTĐT Cơ điện tử Nagaoka, Hệ thống nhúng thông minh và IoT, Công nghệ thông tin Việt-Nhật", p74, h74, r74)
    return [s71, s72, s73, s74], [("7.1", h71, r71, 19), ("7.2", h72, r72, 20),
                                  ("7.3", h73, r73, 21), ("7.4", h74, r74, 21)]


def appendix_viii(pdf):
    text = "\n".join((pdf.pages[i].extract_text() or "") for i in (21, 22))
    matches = list(re.finditer(r"(?m)^([1-6])\. (.+)", text))
    assert [int(m[1]) for m in matches] == list(range(1, 7))
    programs = ["Tiếng Anh Khoa học Kỹ thuật và Công nghệ", "Tiếng Anh Chuyên nghiệp Quốc tế (IPE)",
                "CTĐT Tiếng Trung Khoa học và Công nghệ", "CTĐT Tiếng Hàn Khoa học và Công nghệ"]
    sections = []
    for index, match in enumerate(matches[:4]):
        body = text[match.end():matches[index + 1].start()].strip()
        if index == 0 and body.startswith("Công nghệ\n"):
            body = body.split("\n", 1)[1]
        scope = f"<!-- applies_to: level=dai_hoc; cohorts=K71 trở đi; programs={programs[index]} -->"
        title = programs[index] if programs[index].startswith("CTĐT ") else "CTĐT " + programs[index]
        sections.append(f"## Phụ lục VIII mục {index+1} — {LABEL}: Chuẩn đầu ra ngoại ngữ {title}\n\n{scope}\n\n{normalize_pdf_lines(body)}")
    tables = []
    for number, page, program, title in [(5, 21, programs[2], "Xếp bậc HSK và HSKK tiếng Trung Quốc"),
                                         (6, 22, programs[3], "Xếp bậc TOPIK tiếng Hàn Quốc")]:
        raw = clean_table(pdf.pages[page].extract_tables()[0])
        assert len(raw) == 2 and len(raw[0]) == 7
        headers = ["Chứng chỉ", "Bậc trình độ theo KNLNNVN"]
        rows = [[raw[0][n], raw[1][n]] for n in range(1, 7)]
        section = table_section("VIII", str(number), title + f" cho {program}", program, headers, rows)
        sections.append(section.replace(f"Phụ lục VIII Bảng {number}", f"Phụ lục VIII mục {number}", 1))
        tables.append((str(number), headers, rows, page + 1))
    return sections, tables


def main():
    meta = json.loads((FOLDER / "meta.json").read_text(encoding="utf-8-sig"))
    source = FOLDER / "source.pdf"
    assert hashlib.sha256(source.read_bytes()).hexdigest() == meta["sha256"]
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 23
        articles = sections_for_articles(pdf)
        app1, rows1 = appendix_i(pdf)
        app2, rows2 = appendix_ii(pdf)
        app3, tables3 = appendix_iii(pdf)
        app4, tables4 = appendix_iv(pdf)
        app5, tables5 = appendix_v(pdf)
        app6, tables6 = appendix_vi(pdf)
        app7, tables7 = appendix_vii(pdf)
        app8, tables8 = appendix_viii(pdf)
    front = {
        "source_id": SID, "topic": "09_ngoai_ngu",
        "title": "Quy định về phân loại trình độ đầu vào, chương trình ngoại ngữ cơ bản và chuẩn ngoại ngữ yêu cầu đối với sinh viên đại học hình thức chính quy (ban hành kèm quyết định ký số ngày 07/09/2026, bản công bố không ghi số)",
        "doc_type": "quy_dinh", "decision_number": None, "issued_on": "2026-09-07",
        "effective_from": "học kỳ 1 năm học 2026-2027",
        "supersedes": ["10728/QĐ-ĐHBK ngày 26/09/2025 đối với sinh viên từ khóa 71 trở đi (khoản 2 Điều 7)"],
        "validity": "hien_hanh",
        "applies_to": {"level": ["dai_hoc"], "cohorts": "K71 trở đi; ngoại lệ quy đổi chứng chỉ theo khoản 1 Điều 7", "programs": "đại học chính quy"},
        "source_url": meta["url"], "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"], "verification": "bang_tu_anh",
        "scope": "Toàn văn 23 trang: Quyết định ban hành, Quy định Điều 1–7 và Phụ lục I–VIII.",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("---\n" + yaml.safe_dump(front, allow_unicode=True, sort_keys=False) + "---\n"
                   + "\n\n".join(articles + [app1, app2] + app3 + app4 + app5 + app6 + app7 + app8) + "\n", encoding="utf-8")
    print(f"Imported 2 decision articles, 7 regulation articles, Appendix I {len(rows1)} rows, Appendix II {len(rows2)} rows, Appendix III–VIII {[len(rows) for _, _, rows, _ in tables5 + tables6 + tables7 + tables8]}")


if __name__ == "__main__":
    main()
