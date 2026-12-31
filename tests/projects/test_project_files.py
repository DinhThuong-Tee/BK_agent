"""What a project reads from each kind of file and which passages a question gets: the trial with one file of every kind
(2026-12-31) found sheets left unread, passages picked by everyday words and sources the answer never used."""
import gzip
import io
import struct
import zipfile
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
from xml.sax.saxutils import escape

import pytest
from fastapi import HTTPException

from app import chat_store
from app.core import pii
from app.db.repositories import project_store
from app.skill_runtime.study_projects import legacy_office, project_advisor, project_documents

OLD_XLS = Path(__file__).parents[1] / "document_reader" / "files" / "old.xls.gz"


def xlsx(*sheets) -> bytes:
    """(name, state, rows) of each sheet; a number is written as Excel stores it, a text inline."""
    space = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    links = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as book:
        book.writestr("xl/workbook.xml", f"<workbook {space} {links}><sheets>" + "".join(
            f'<sheet name="{escape(name)}" sheetId="{at}" state="{state}" r:id="r{at}"/>'
            for at, (name, state, _) in enumerate(sheets, 1)) + "</sheets></workbook>")
        book.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                      + "".join(f'<Relationship Id="r{at}" Target="worksheets/s{at}.xml"/>' for at in range(1, len(sheets) + 1))
                      + "</Relationships>")
        for at, (_, _, rows) in enumerate(sheets, 1):
            body = "".join(f'<row r="{line}">' + "".join(
                f'<c r="{chr(65 + column)}{line}"><v>{value}</v></c>' if isinstance(value, float) else
                f'<c r="{chr(65 + column)}{line}" t="inlineStr"><is><t>{escape(value)}</t></is></c>'
                for column, value in enumerate(row)) + "</row>" for line, row in enumerate(rows, 1))
            book.writestr(f"xl/worksheets/s{at}.xml", f"<worksheet {space}><sheetData>{body}</sheetData></worksheet>")
    return out.getvalue()


def workbook_records(*sheets) -> dict[str, bytes]:
    """The Workbook stream of an .xls: (name, hidden, value of A1) of each sheet."""
    def record(kind: int, body: bytes = b"") -> bytes:
        return struct.pack("<HH", kind, len(body)) + body

    def heads(places):
        return b"".join(record(0x85, struct.pack("<IBBBB", place, hidden, 0, len(name), 1) + name.encode("utf-16-le"))
                        for place, (name, hidden, _) in zip(places, sheets)) + record(0x0A)

    bodies = [record(0x203, struct.pack("<HHHd", 0, 0, 0, value)) + record(0x0A) for _, _, value in sheets]
    start = len(heads([0] * len(sheets)))
    places = [start + sum(map(len, bodies[:index])) for index in range(len(sheets))]
    return {"Workbook": heads(places) + b"".join(bodies)}


@pytest.fixture()
def project(tmp_path, monkeypatch):
    """A project in a database of its own; called with the texts of its files, by name."""
    monkeypatch.setattr(chat_store, "DB_PATH", tmp_path / "chat.sqlite3")
    monkeypatch.setattr(chat_store, "postgres_url", lambda: "")

    def make(**files):
        made, fields = str(uuid4()), project_store.FIELDS
        with project_store.connection() as (conn, p):
            conn.execute(f"INSERT INTO study_projects(id, {', '.join(fields)}) VALUES ({', '.join([p] * (len(fields) + 1))})",
                         (made, f"Dự án {made}", *[""] * (len(fields) - 1)))
        for name, content in files.items():
            project_store.add_document(made, name.replace("__", "."), content)
        return made
    return make


def sources(passages) -> list[str]:
    return [passage[1] for passage in passages]


# --- Excel: every sheet -------------------------------------------------------------------------------------------

def test_every_sheet_excel_shows_is_read_and_named(project):
    data = xlsx(("Điểm", "visible", [["Tên", "Tổng"], ["Lan", 8.1999999999999993]]), ("Nháp", "hidden", [["bí mật nháp"]]),
                ("Bảo vệ", "visible", [["Phòng"], ["D9-507"]]))
    text = project_documents.extract_document("diem.xlsx", data)
    assert text == "Trang tính: Điểm\nTên,Tổng\nLan,8.2\n\fTrang tính: Bảo vệ\nPhòng\nD9-507\n"
    found = project_documents.relevant_chunks(project(diem__xlsx=text), "bảo vệ ở phòng nào")
    assert found[0][2] == "trang tính Bảo vệ" and "D9-507" in found[0][3]


def test_a_workbook_of_one_sheet_is_its_table_alone():
    assert project_documents.extract_document("a.xlsx", xlsx(("Sheet1", "visible", [["Mã", "Tên"]]))) == "Mã,Tên\n"
    old = project_documents.workbook("a.xls", gzip.decompress(OLD_XLS.read_bytes()))
    assert len(old) == 1


def test_an_old_workbook_gives_its_sheets_too():
    sheets = legacy_office._xls_sheets(workbook_records(("Vật tư", 0, 125000.0), ("Ẩn", 1, 1.0), ("Kho", 0, 8.1999999999999993)))
    assert sheets == [("Vật tư", [["125000"]]), ("Kho", [["8.2"]])]


def test_a_sheet_too_long_to_keep_is_named_not_dropped_in_silence():
    long = [["x" * 1000]] * 299
    text = project_documents.workbook_text([("Một", [["a"]]), ("Dài", long), ("Ba", [["c"]])])
    assert "Trang tính: Một" in text and "Trang tính: Ba" in text and "Trang tính: Dài" not in text
    assert text.endswith("[Tệp quá dài nên chưa đọc các trang tính: Dài]") and len(text) <= project_documents.MAX_EXTRACTED_CHARS


# --- Text files as Windows saves them -----------------------------------------------------------------------------

def test_a_text_file_is_read_in_the_encodings_notepad_writes():
    text = "Quỹ lớp còn 1.000 đồng"
    for data in (text.encode(), text.encode("utf-8-sig"), text.encode("utf-16")):
        assert project_documents.extract_document("a.txt", data) == text
    assert project_documents.plain_text("Ti\u00ea\u0301ng Vi\u00ea\u0323t: \u0111\u00f4\u0300ng".encode("cp1258")) == "Tiếng Việt: đồng"


def test_a_file_that_is_no_text_is_refused_with_what_to_do():
    for data in (b"\x89PNG\r\n\x1a\n\x00\x00\xff\xfe", bytes(range(256)), b"\xff", bytes(range(128, 256))):
        with pytest.raises(HTTPException) as refused:
            project_documents.plain_text(data)
        assert refused.value.status_code == 422 and "UTF-8" in refused.value.detail and "Notepad" in refused.value.detail


# --- Which passages a question gets -------------------------------------------------------------------------------

def test_everyday_words_do_not_outrank_the_words_that_name_the_topic(project):
    common = "Theo kế hoạch, có mấy việc phải làm theo thứ tự. Có mấy nhóm làm theo tài liệu. "
    made = project(a__md=common + "Nhóm một.", b__md=common * 2 + "Nhóm hai.", c__md=common * 3 + "Nhóm ba.",
                   chuong_trinh__md="Danh sách học phần. " + "Khối kiến thức cơ sở ngành và chuyên ngành. " * 12 + "IT3080 | 3 tín chỉ")
    assert sources(project_documents.relevant_chunks(made, "Học phần IT3080 có mấy tín chỉ theo tài liệu?"))[0] == "chuong_trinh.md"


def test_a_word_with_other_accents_is_another_word(project):
    made = project(a__md="Phân phân phân: bón phân cho cây.", b__md="Phần mềm Chim Lạc.", c__md="Ghi chép khác.")
    assert sources(project_documents.relevant_chunks(made, "phần mềm"))[0] == "b.md"
    assert sources(project_documents.relevant_chunks(made, "bón phân"))[0] == "a.md"
    assert set(sources(project_documents.relevant_chunks(made, "phan"))) == {"a.md", "b.md"}  # typed without accents


def test_a_summary_of_all_the_documents_opens_every_one(project):
    made = project(**{f"tep{index}__md": f"Nội dung riêng số {index}. " * 200 for index in range(12)})
    found = project_documents.relevant_chunks(made, "Tóm tắt tất cả các tài liệu trong dự án")
    assert sorted(set(sources(found))) == sorted(f"tep{index}.md" for index in range(12))


# --- Names --------------------------------------------------------------------------------------------------------

def test_a_lecturer_named_with_a_title_is_kept_and_a_student_is_not():
    text = ("Giảng viên phụ trách: TS. Hoàng Minh Khuê, phòng B7-412. GVHD: Trần Thị Mai\n"
            "Mã lớp,Điểm,GV\nNguyễn Văn An,8.5,x\nHọ tên: Lê Văn Bình. Thầy Đinh Công Minh dạy")
    keep = pii.titled_names(text)
    assert keep == ["Hoàng Minh Khuê", "Trần Thị Mai"]
    hidden = pii.redact_user_text(text, keep=keep)
    assert "TS. Hoàng Minh Khuê" in hidden and "Trần Thị Mai" in hidden
    assert not any(name in hidden for name in ("Nguyễn Văn An", "Lê Văn Bình", "Đinh Công Minh"))


# --- What the model is told and the sources shown -----------------------------------------------------------------

def test_the_sources_are_the_passages_the_answer_names():
    chunks = [(3.0, "a.pdf", "trang 1", "x"), (2.0, "a.pdf", "trang 12", "y"), (1.0, "ba.pdf", "trang 1", "z")]
    cited = project_advisor.cited_passages
    assert cited("Đáp án là 5 (a.pdf, trang 12).", chunks) == [chunks[1]]
    assert cited("Theo tệp A.PDF thì là 5.", chunks) == chunks[:2]
    assert cited("Có ở (ba.pdf, trang 1).", chunks) == [chunks[2]]
    assert cited("Theo ảnh bạn gửi thì thi ngày 26/01.", chunks) == []


def test_the_model_gets_every_file_name_and_what_it_cannot_do(project, monkeypatch):
    sent = []

    def create(**request):
        sent.append(request["messages"])
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content="Cổng 9327 (huong-dan.md, đoạn 1)."))])
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(project_advisor.llm, "model_ready", lambda *_, **__: True)
    monkeypatch.setattr(project_advisor.llm, "make_client", lambda *_, **__: client)
    made = project(**{"huong-dan__md": "Chim Lạc chạy cổng 9327. Giảng viên: TS. Hoàng Minh Khuê.", "khac__md": "Nguyễn Văn An được 8 điểm."})
    result = project_advisor.answer(made, "Chim Lạc chạy cổng nào?")
    system, user = sent[0][0]["content"], sent[0][1]["content"]
    assert "Tất cả tệp của dự án (2): huong-dan.md; khac.md" in user
    assert "Tệp không có trích đoạn trong lượt này: khac.md" in user and "TS. Hoàng Minh Khuê" in user
    assert "không đặt lịch hay nhắc" in system and "«Trò chuyện»" in system
    assert [citation.source for citation in result.citations] == ["huong-dan.md"]
    project_advisor.answer(made, "Tóm tắt tất cả tài liệu")
    assert "Tệp nào cũng có trích đoạn" in sent[1][1]["content"] and "Nguyễn Văn An" not in sent[1][1]["content"]
