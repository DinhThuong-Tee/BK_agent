"""Text of Word, PowerPoint, Excel and PDF files, and the same files with some of it changed (app/core/documents/). The files
are made by made.py; that real Office opens what comes out was checked by hand (docs/computer_files.md)."""
from __future__ import annotations

import io
import zipfile

import pytest

from app.core.documents import formats, office, pdf
from app.core.documents.ooxml import Unreadable
from tests.files import made


def edit(old, new, every=False):
    return {"old": old, "new": new, "every": every}


def cell(ref, value, sheet=None):
    return {"cell": ref, "value": value, **({"sheet": sheet} if sheet else {})}


def changed(name, data, *edits):
    return formats.edited(name, data, list(edits), None)


# --- Word -------------------------------------------------------------------------------------------------------------

def test_words_change_and_all_around_them_stays():
    data = made.word(made.paragraph("Hạn nộp: ", made.run("thứ ", "<w:b/>"), made.run("hai", "<w:i/>"), look='<w:jc w:val="center"/>'), "Đoạn cuối", header="Đầu trang")
    new = changed("a.docx", data, edit("thứ hai", "thứ <sáu> & bảy"), edit("Đầu trang", "Tiêu đề mới"))
    assert "Hạn nộp: thứ <sáu> & bảy\nĐoạn cuối" in formats.text("a.docx", new) and "Tiêu đề mới" in formats.text("a.docx", new)
    xml = made.part(new, "word/document.xml")
    assert "<w:b/>" in xml and '<w:jc w:val="center"/>' in xml and "&lt;sáu&gt; &amp; bảy" in xml
    with zipfile.ZipFile(io.BytesIO(data)) as before, zipfile.ZipFile(io.BytesIO(new)) as after:
        assert before.namelist() == after.namelist()
        assert before.read("word/media/anh.png") == after.read("word/media/anh.png")


def test_paragraphs_are_put_in_and_taken_out():
    bullet = '<w:pStyle w:val="ListBullet"/>'
    data = made.word("Mở đầu", made.paragraph("Một", look=bullet), made.paragraph("Hai", look=bullet), "Kết")
    more = changed("a.docx", data, edit("Một\nHai", "Một\nChen giữa\nHai\nBa"))
    assert formats.text("a.docx", more).endswith("Mở đầu\nMột\nChen giữa\nHai\nBa\nKết")
    assert made.part(more, "word/document.xml").count("ListBullet") == 4  # a new paragraph looks like the one it follows
    fewer = changed("a.docx", more, edit("Chen giữa", ""), edit("Hai\nBa", "Hai"))
    assert formats.text("a.docx", fewer).endswith("Mở đầu\nMột\nHai\nKết")


def test_an_edit_must_name_one_place():
    data = made.word("Tuần 1: đọc", "Tuần 2: đọc")
    for wrong, why in ((edit("viết", "x"), "không có trong tệp"), (edit("đọc", "x"), "có ở 2 chỗ")):
        with pytest.raises(Unreadable, match=why):
            changed("a.docx", data, wrong)
    assert formats.text("a.docx", changed("a.docx", data, edit("đọc", "làm bài", every=True))).endswith("Tuần 1: làm bài\nTuần 2: làm bài")


def test_a_cell_of_a_table_keeps_its_paragraph():
    row = lambda *cells: "<w:tr>" + "".join(f"<w:tc>{made.paragraph(text)}</w:tc>" for text in cells) + "</w:tr>"
    data = made.word(f"<w:tbl>{row('Môn', 'Điểm')}{row('Toán', '7')}</w:tbl>", "Hết")
    new = changed("a.docx", data, edit("Toán", ""))
    assert made.part(new, "word/document.xml").count("<w:p>") == made.part(data, "word/document.xml").count("<w:p>")  # Word needs one in every cell


# --- PowerPoint, Excel ------------------------------------------------------------------------------------------------

def test_a_slide():
    data = made.slides(["Nhóm 5", "Xác suất"], ["Bayes", "Chuẩn"])
    assert formats.text("a.pptx", data) == "[Slide 1]\nNhóm 5\nXác suất\n[Slide 2]\nBayes\nChuẩn"
    new = changed("a.pptx", data, edit("Nhóm 5", "Nhóm 7"), edit("Bayes\nChuẩn", "Bayes\nPoisson\nChuẩn"))
    assert formats.text("a.pptx", new) == "[Slide 1]\nNhóm 7\nXác suất\n[Slide 2]\nBayes\nPoisson\nChuẩn"
    for old in ("[Slide 2]", "Xác suất\n[Slide 2]\nBayes"):
        with pytest.raises(Unreadable):
            changed("a.pptx", data, edit(old, "x"))


ROWS = ('<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
        '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>7</v></c><c r="C2" s="1"><v>46000</v></c><c r="D2" s="2"><v>0.5</v></c><c r="E2" t="s"><v>3</v></c></row>'
        '<row r="4"><c r="B4"><f>SUM(B2:B3)</f><v>7</v></c></row>')


def test_cells_of_a_sheet():
    data = made.sheet(ROWS)
    assert "[Bảng «Điểm»]\nA1: Môn | B1: Điểm\nA2: Giải tích | B2: 7" in formats.text("a.xlsx", data) and "B4: 7 (=SUM(B2:B3))" in formats.text("a.xlsx", data)
    new = formats.edited("a.xlsx", data, None, [cell("B2", "8,5"), cell("A3", "Đại số <2>"), cell("B3", "9"), cell("C2", "25/12/2026"), cell("D2", "75%"),
                                                cell("E2", "20229999"), cell("C4", "=B4*2", "Điểm"), cell("A1", "")])
    xml = made.part(new, "xl/worksheets/sheet1.xml")
    for wanted in ('<c r="B2"><v>8.5</v></c>', 'Đại số &lt;2&gt;', '<c r="C2" s="1"><v>46381</v></c>', '<c r="D2" s="2"><v>0.75</v></c>', "<f>B4*2</f>", "20229999</t>"):
        assert wanted in xml, wanted
    assert xml.index('r="A3"') < xml.index('r="B3"') < xml.index('r="B4"') < xml.index('r="C4"') and "Môn" not in formats.text("a.xlsx", new)
    assert 'fullCalcOnLoad="1"' in made.part(new, "xl/workbook.xml")  # Excel counts again when it opens the file


@pytest.mark.parametrize("values, why", [
    ([cell("B9", "1", "Khác")], "không có bảng"), ([cell("9B", "1")], "9B"), ([cell("B2", '=HYPERLINK("http://x.example")')], "gọi ra ngoài"),
    ([cell("B2", "=WEBSERVICE(A1)")], "gọi ra ngoài"), ([cell("B7", "x")], "ô gộp A7:C7")])
def test_cells_that_are_refused(values, why):
    with pytest.raises(Unreadable, match=why):
        formats.edited("a.xlsx", made.sheet(ROWS, '<mergeCells count="1"><mergeCell ref="A7:C7"/></mergeCells>'), None, values)


# --- PDF --------------------------------------------------------------------------------------------------------------

def test_words_of_a_pdf_change_in_their_line():
    data = made.pdf(["Report", "The teacher is very strict today.", "Lan\t7", "Lan is in two lines"], ["Page two"])
    assert formats.text("a.pdf", data) == "[Trang 1]\nReport\nThe teacher is very strict today.\nLan 7\nLan is in two lines\n[Trang 2]\nPage two"
    new = changed("a.pdf", data, edit("very strict", "rất nghiêm"), edit("Page two", "Trang hai"))
    assert formats.text("a.pdf", new) == "[Trang 1]\nReport\nThe teacher is rất nghiêm today.\nLan 7\nLan is in two lines\n[Trang 2]\nTrang hai"
    assert pdf.pages(new) == 2 and pdf.picture(new, 0, 400).startswith(b"\x89PNG") and pdf.picture(new, 0, 400) != pdf.picture(data, 0, 400)
    with pytest.raises(IndexError):
        pdf.picture(new, 2, 400)
    for wrong, why in ((edit("Lan", "Hoa"), "có ở 2 chỗ"), (edit("Report\nThe", "x"), "một dòng"), (edit("Report", "x" * 400), "dài quá")):
        with pytest.raises(Unreadable, match=why):
            changed("a.pdf", data, wrong)


def test_a_scan_and_a_broken_file():
    with pytest.raises(Unreadable, match="bản quét"):
        formats.text("a.pdf", made.pdf([]))
    for name in ("a.pdf", "a.docx", "a.pptx", "a.xlsx"):
        with pytest.raises(Unreadable):
            formats.text(name, b"not one at all")
        with pytest.raises(Unreadable):
            formats.edited(name, b"PK\x03\x04", [edit("a", "b")], None if name != "a.xlsx" else [cell("A1", "x")])


# --- Text files, new files, kinds -------------------------------------------------------------------------------------

def test_a_text_file_keeps_its_encoding_and_line_ends():
    for mark, encoding in ((b"", "utf-8"), (b"\xef\xbb\xbf", "utf-8"), (b"\xff\xfe", "utf-16-le")):
        data = mark + "một\r\nhai\r\nba\r\n".encode(encoding)
        assert changed("a.txt", data, edit("một\nhai", "MỘT\nthêm\nhai")) == mark + "MỘT\r\nthêm\r\nhai\r\nba\r\n".encode(encoding)
    with pytest.raises(Unreadable, match="UTF-8"):
        changed("cu.txt", b"\xd0i\xea m\xecnh", edit("m", "x"))
    with pytest.raises(Unreadable, match="không phải tệp chữ"):
        changed("x.txt", b"\x00\x01", edit("m", "x"))


def test_new_files():
    data = formats.made("bao-cao.docx", "# Báo cáo\n\nĐoạn **đậm** & <lạ>.\n\n1. Một\n2. Hai\n\n| Môn | Điểm |\n|---|---|\n| Toán | 8 |\n")
    text = formats.text("bao-cao.docx", data)
    assert all(part in text for part in ("Báo cáo", "Đoạn đậm & <lạ>.", "Một", "Toán")) and "**" not in text and "|---" not in text
    assert changed("bao-cao.docx", data, edit("Toán", "Đại số")) != data  # and is edited like any other
    assert formats.made("diem.csv", "Môn,Điểm\n").startswith(b"\xef\xbb\xbfM") and formats.made("a.md", "x\n") == b"x\n"
    for name in ("a.pdf", "a.xlsx", "a.exe", "a"):
        with pytest.raises(Unreadable):
            formats.made(name, "x")


def test_each_kind_has_its_way_and_the_rest_is_refused():
    for name, edits, cells in (("a.xlsx", [edit("a", "b")], None), ("a.docx", None, [cell("A1", "x")]), ("a.txt", None, None)):
        data = {"a.xlsx": made.sheet(ROWS), "a.docx": made.word("a"), "a.txt": b"a"}[name]
        with pytest.raises(Unreadable, match="bằng"):
            formats.edited(name, data, edits, cells)
    for name in ("a.png", "a.zip", "a.exe", "a.lnk"):
        with pytest.raises(Unreadable, match="chưa sửa được loại tệp"):
            formats.kind(name, b"")
    with pytest.raises(Unreadable, match="mật khẩu"):
        formats.kind("khoa.docx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")


def test_without_office_it_says_so(monkeypatch):
    monkeypatch.setattr(office, "_installed", lambda program: False)
    assert not office.available(".docx") and not office.available(".pdf")
    for call in (lambda: office.as_pdf(b"x", ".docx"), lambda: office.modern(b"x", ".doc")):
        with pytest.raises(Unreadable, match="Microsoft Word"):
            call()


def test_an_office_that_does_not_answer_is_left_alone_for_a_while(monkeypatch):
    import subprocess

    ran = []

    def slow(script, seconds, **values):
        ran.append(script)
        if script is office._SCRIPT:
            raise subprocess.TimeoutExpired("powershell", seconds)

    monkeypatch.setattr(office, "_installed", lambda program: True)
    monkeypatch.setattr(office, "_failed", {})
    monkeypatch.setattr(office, "_powershell", slow)
    with pytest.raises(Unreadable, match="không trả lời"):
        office.as_pdf(b"x", ".docx")
    assert ran == [office._SCRIPT, office._END] and not office.available(".docx") and office.available(".xlsx")
