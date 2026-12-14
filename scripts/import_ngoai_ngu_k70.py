"""Import QĐ 10728 (K70) and its certificate conversion table from HUST PDF."""

import random
import re
from pathlib import Path

import pdfplumber


ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "data/corpus_sources/qd10728-2025/source.pdf"
URL = "https://storage.googleapis.com/hust-files/info-portal/files/DTDH_QDQC/Hoctap/06_%20Quy%20%C4%91%E1%BB%8Bnh%20ngo%E1%BA%A1i%20ng%E1%BB%AF%20t%E1%BB%AB%20K70_ch%C3%ADnh%20quy_final.pdf"  # moved from ctt.hust.edu.vn (closed); same sha256, see meta.json url_moved
OUT = ROOT / "data/corpus_updates/zz_ngoai_ngu_k70_qd10728.md"

HEADERS = [
    "Bậc NLNNVN", "Phân bậc", "CEFR", "TOEIC Placement", "VSTEP",
    "APTIS ESOL", "IELTS Academic", "PEIC", "PTE Academic", "Linguaskill",
    "Cambridge Assessment English", "Cambridge English Tests", "TOEIC Nghe",
    "TOEIC Đọc", "TOEIC Nói", "TOEIC Viết", "TOEFL iBT", "TOEFL ITP",
]


def numbers(value):
    return re.findall(r"\d+(?:[.,]\d+)?", value)


def main():
    with pdfplumber.open(PDF) as pdf:
        assert len(pdf.pages) == 20
        body = "\n".join(page.extract_text() or "" for page in pdf.pages[1:5])
        appendix = pdf.pages[5].extract_text() + "\n" + pdf.pages[6].extract_text()
        tables = pdf.pages[5].extract_tables()
        program_table = pdf.pages[4].extract_tables()[0]
    assert len(tables) == 1 and len(tables[0]) == 11
    assert len(program_table) == 34 and all(len(row) == 2 for row in program_table)
    assert all(len(row) == 18 for row in tables[0])
    matches = list(re.finditer(r"(?m)^Điều (\d+)\. ([^\n]+)", body))
    assert [int(m[1]) for m in matches] == list(range(1, 8))
    articles = []
    checks = {}
    for i, match in enumerate(matches):
        raw = body[match.end():matches[i + 1].start() if i + 1 < len(matches) else len(body)]
        if i == 6:
            raw = raw.split("Phụ lục I", 1)[0]
        content = re.sub(r"(?m)^\s*\d{1,2}\s*$", "", raw)
        content = re.sub(r"\n{3,}", "\n\n", content).strip()
        assert numbers(content) == numbers(re.sub(r"(?m)^\s*\d{1,2}\s*$", "", raw))
        checks[int(match[1])] = numbers(content)
        articles.append(f"## Điều {match[1]} — QĐ 10728/QĐ-ĐHBK: {match[2]}\n\n{content}")
    assert "Phụ lục II" in appendix and "Bảng 2.1" in appendix
    table_lines = ["| " + " | ".join(HEADERS) + " |", "|" + "---|" * len(HEADERS)]
    rows = [[re.sub(r"\s+", " ", cell or "").strip().replace("|", "/") for cell in row]
            for row in tables[0][2:]]
    # Repeat only cells spanning multiple rows in the page-6 PDF image.
    for first, last, columns in [(1, 3, (0, 2, 5, 7, 10, 11)),
                                 (2, 3, (6,)), (4, 5, (0, 2, 5, 7, 10))]:
        for column in columns:
            assert rows[first][column], (first, column)
            for index in range(first + 1, last + 1):
                assert not rows[index][column], (index, column)
                rows[index][column] = rows[first][column]
    # These cells are crossed out in the PDF; they do not state a score.
    for index, columns in {0: (4, 10), 1: (4,), 2: (4,), 3: (4,),
                           8: (3, 4, 12, 13, 14, 15, 17)}.items():
        for column in columns:
            assert not rows[index][column], (index, column)
            rows[index][column] = "—"
    # Bậc 1/4/5/6 has no sublevel in the printed table; keep those
    # genuinely empty cells empty and document them in verify.md.
    assert all(not rows[index][1] for index in (0, 6, 7, 8))
    assert all(cell or column == 1 and index in (0, 6, 7, 8)
               for index, row in enumerate(rows) for column, cell in enumerate(row))
    for cells in rows:
        table_lines.append("| " + " | ".join(cells) + " |")
    appendix_notes = appendix.split("Ghi chú:", 1)[1]
    articles[-1] += (
        "\n\n**Phụ lục II — Bảng 2.1: Quy đổi tương đương các chứng chỉ tiếng Anh.** "
        "Bảng này áp dụng cho toàn bộ khóa đối với chứng chỉ cấp từ ngày QĐ 10728 có hiệu lực; "
        "ô trống trong PDF được giữ trống, không nội suy điểm.\n\n"
        + "\n".join(table_lines) + "\n\n**Ghi chú và điều kiện quy đổi của Phụ lục II:**\n" + appendix_notes.strip()
    )
    program_rows = []
    category = ""
    for name, language in program_table[1:]:
        name = re.sub(r"^\d+\.\s*|^-\s*", "", name).strip()
        if language is None:
            category = name
            continue
        group = name if name.startswith(("Các CTĐT tài năng", "Các CTĐT Việt-Pháp")) else category
        program_rows.append((group, name, language.replace("\n", " ")))
    assert len(program_rows) == 30
    program_lines = ["| Nhóm CTĐT | Chương trình | Ngoại ngữ chính |", "|---|---|---|"]
    program_lines.extend(f"| {group} | {name} | {language} |" for group, name, language in program_rows)
    articles.append("## Phụ lục I — QĐ 10728/QĐ-ĐHBK: Danh mục CTĐT và ngoại ngữ chính từ K70\n\n"
                    "Phạm vi: CTĐT đại học chính quy từ K70 theo Điều 7 của Quy định. Mỗi dòng ghi một chương trình hoặc nhóm chương trình và ngoại ngữ chính yêu cầu.\n\n"
                    + "\n".join(program_lines))
    sampled = sorted(random.Random(20261114).sample(range(1, 8), 5))
    assert all(checks[n] == numbers(articles[n - 1].split("\n\n", 1)[1].split("**Phụ lục II", 1)[0]) for n in sampled)
    front = (
        "---\n"
        "topic: 09_ngoai_ngu\n"
        "status: verified_pdf\n"
        "checked_on: '2026-11-14'\n"
        f"source_url: {URL}\n"
        "decision_number: 10728/QĐ-ĐHBK\n"
        "scope: Áp dụng từ K70; Phụ lục II áp dụng mọi khóa với chứng chỉ cấp từ ngày hiệu lực QĐ 10728.\n"
        "---\n"
    )
    OUT.write_text(front + "\n\n".join(articles) + "\n", encoding="utf-8")
    print(f"Imported 7/7 articles; Table 2.1 has {len(tables[0])-2} rows; checked numeric tokens in articles {sampled}")


if __name__ == "__main__":
    main()
