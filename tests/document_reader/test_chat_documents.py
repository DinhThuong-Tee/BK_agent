"""PDF, Word, PowerPoint and the old Office formats (.doc, .ppt, .xls) sent in a plain chat (owner, 2026-12-24).
tests/document_reader/files holds old files written by LibreOffice, gzipped."""
import gzip
import random
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.skill_runtime.study_projects import legacy_office, project_documents

FILES = Path(__file__).parent / "files"


def old(name: str) -> bytes:
    return gzip.decompress((FILES / f"{name}.gz").read_bytes())


def pdf(pages: int) -> bytes:
    objects = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[" + " ".join(f"{4 + 2 * i} 0 R" for i in range(pages)) + f"]/Count {pages}>>",
               "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    for number in range(pages):
        words = f"BT /F1 12 Tf 20 100 Td (Page number {number + 1} of the lecture) Tj ET"
        objects += [f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]/Resources<</Font<</F1 3 0 R>>>>/Contents {5 + 2 * number} 0 R>>",
                    f"<</Length {len(words)}>>\nstream\n{words}\nendstream"]
    out, places = b"%PDF-1.4\n", []
    for index, body in enumerate(objects, 1):
        places.append(len(out))
        out += f"{index} 0 obj\n{body}\nendobj\n".encode()
    table = "".join(f"{place:010d} 00000 n \n" for place in places)
    return out + f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n{table}trailer<</Size {len(objects) + 1}/Root 1 0 R>>\nstartxref\n{len(out)}\n%%EOF".encode()


def test_an_old_word_file_with_its_table():
    assert project_documents.extract_document("Bài.DOC", old("old.doc")) == "Điều kiện xét tốt nghiệp\nMã HP\tTC\nIT3080\t3"


def test_the_old_vietnamese_fonts_become_unicode_and_other_text_stays():
    assert "Trường đại học Bách khoa Hà Nội" in project_documents.extract_document("a.doc", old("vntime.doc"))
    for text in ("Copyright © 2026 «abc» ® 50 µm test", "Điều kiện «A» ® ¹ ¸", "plain"):
        assert legacy_office.from_tcvn3(text) == text


def test_an_old_powerpoint_file_keeps_the_order_shown_and_the_slide_numbers():
    text = project_documents.extract_document("a.ppt", old("old.ppt"))
    assert text.split("\f") == ["Chương 2: Mạng", "Chương 1: Mạng"]  # the second slide was moved first
    assert project_documents.numbered_pages("a.ppt", text) == "[Slide 1]\nChương 2: Mạng\n\n[Slide 2]\nChương 1: Mạng"


def test_an_old_excel_file_with_strings_cut_across_records_formulas_and_truth_values():
    rows = project_documents.sheet_rows("a.xls", old("old.xls"))
    assert len(rows) == 1502 and rows[0] == ["Khoản", "Số tiền", "Gấp đôi"] and rows[-1] == ["Hết", "TRUE", "-12.5"]
    assert all(row == [f"Ăn trưa số {index} ở quán cơm bình dân gần trường", "100", "200"] for index, row in enumerate(rows[1:-1]))


def test_what_the_file_holds_counts_not_its_name():
    assert "tốt nghiệp" in project_documents.extract_document("a.docx", old("old.doc"))
    page = "<html><body><table><tr><th>Mã lớp</th><td>178810</td></tr></table></body></html>".encode()
    assert project_documents.sheet_rows("diem.xls", page) == [["Mã lớp", "178810"]]  # a site's «xuất Excel»
    with pytest.raises(HTTPException) as refused:
        project_documents.sheet_rows("a.xls", old("old.doc"))
    assert refused.value.status_code == 422


def test_damaged_files_are_refused_never_a_crash():
    dice = random.Random(5)
    for name in ("old.doc", "old.ppt", "old.xls"):
        data = old(name)
        for turn in range(40):
            broken = bytearray(data[:dice.randrange(100, len(data))] if turn % 3 == 0 else data)
            for _ in range(dice.choice([1, 20, 400])):
                broken[dice.randrange(len(broken))] = dice.randrange(256)
            try:
                project_documents.extract_document(name, bytes(broken))
            except HTTPException as refused:
                assert refused.status_code in (413, 422)


def test_a_long_pdf_is_read_up_to_what_a_chat_keeps_but_refused_in_a_project():
    book = pdf(project_documents.PDF_MAX_PAGES + 10)
    text = project_documents.extract_document("a.pdf", book, 200)
    assert 200 < len(text) < 400 and project_documents.numbered_pages("a.pdf", text).startswith("[Trang 1]\nPage number 1 of")
    with pytest.raises(HTTPException) as refused:
        project_documents.extract_document("a.pdf", book)
    assert refused.value.status_code == 413
