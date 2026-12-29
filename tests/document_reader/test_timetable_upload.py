"""The term's timetable sent in chat (document_reader/attachments.py): kept whole for the timetable tools, so the student
never has to know the app's folders. Any other table is read as text."""
import csv
import gzip
import io
import os
import zipfile
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote
from uuid import uuid4
from xml.sax.saxutils import escape

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import chat_store
from app.core.chat.routes import router
from mcp_servers.services.academic_registration import timetable
from mcp_servers.services.timetable_lookup import lookup

HEADER = ["Kỳ", "Mã_lớp", "Mã_HP", "Tên_HP", "Thứ", "Thời_gian", "Kíp", "Tuần", "Phòng"]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def rows(count=400, term="20261"):
    return [[term, str(700000 + index), "IT3080" if index == count - 1 else "IT1110", "Mạng máy tính", "3", "0645-0910",
             "Sáng", "2-9,11-18", "TC-208"] for index in range(count)]


def xlsx(table) -> bytes:
    sheet = "".join("<row>" + "".join(f'<c r="{chr(65 + column)}{line}" t="inlineStr"><is><t>{escape(value)}</t></is></c>'
                                      for column, value in enumerate(row)) + "</row>" for line, row in enumerate(table, 1))
    space = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as book:
        book.writestr("xl/workbook.xml", f'<workbook {space} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/'
                                         'relationships"><sheets><sheet name="a" sheetId="1" r:id="r1"/></sheets></workbook>')
        book.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                                                    'relationships"><Relationship Id="r1" Target="worksheets/s.xml"/></Relationships>')
        book.writestr("xl/worksheets/s.xml", f"<worksheet {space}><sheetData>{sheet}</sheetData></worksheet>")
    return out.getvalue()


def as_csv(table) -> bytes:
    out = io.StringIO()
    csv.writer(out).writerows(table)
    return out.getvalue().encode("utf-8-sig")


@pytest.fixture()
def send():
    app = FastAPI()
    app.include_router(router)
    client, session = TestClient(app), str(uuid4())

    def post(name, content, media=XLSX):
        response = client.post(f"/v1/chat/attachments?session_id={session}", content=content,
                               headers={"Content-Type": media, "X-Filename": quote(name)})
        return response, session
    return post


def kept():
    return sorted(path.name for path in timetable.FOLDER.glob("*")) if timetable.FOLDER.is_dir() else []


@pytest.mark.parametrize("name, build, media", [("Thời khóa biểu.xlsx", xlsx, XLSX), ("Thời khóa biểu.csv", as_csv, "text/plain")])
def test_a_timetable_sent_in_chat_answers_the_next_lookup(send, name, build, media):
    assert "gửi vào khung chat" in lookup.answer("IT3080")[0]
    header = ["Mã\nlớp" if build is xlsx and cell == "Mã_lớp" else cell for cell in HEADER]
    response, session = send(name, build([["THỜI KHÓA BIỂU KỲ 20261"], header, *rows()]), media)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["timetable"] == {"name": f"Thời khóa biểu_20261{Path(name).suffix}", "term": "20261", "classes": 400}
    assert body["truncated"] is False
    text = chat_store.attachment_text(session, body["attachment_id"])
    assert "20261" in text and "400 lớp" in text and "700001" not in text
    answer, status = lookup.answer("IT3080 20261")
    # The last row of the file: nothing was cut at the 30 000 characters of an ordinary attachment.
    assert status == "done" and "700399" in answer and "TC-208" in answer


def test_a_new_term_with_the_same_file_name_keeps_the_old_one(send):
    for term in ("20261", "20262", "20262"):
        assert send("tkb.xlsx", xlsx([HEADER, *rows(term=term)]))[0].status_code == 200
    assert kept() == ["tkb_20261.xlsx", "tkb_20262.xlsx"]


def test_a_short_list_is_the_students_own_and_never_hides_the_terms_file(send):
    response, session = send("lop cua toi.xlsx", xlsx([HEADER, *rows(3)]))
    assert response.status_code == 200 and response.json()["timetable"] is None and kept() == []
    text = chat_store.attachment_text(session, response.json()["attachment_id"])
    assert len(timetable.parse_text(text)) == 3


def test_another_excel_file_is_read_as_text(send):
    response, session = send("chi tieu.xlsx", xlsx([["Khoản", "Số tiền"], *[["Ăn, uống", "50000"]] * 2000]))
    assert response.status_code == 200 and response.json()["truncated"] is True and kept() == []
    assert chat_store.attachment_text(session, response.json()["attachment_id"]).startswith('Khoản,Số tiền\n"Ăn, uống",50000')


def test_a_broken_excel_file_and_a_locked_one_say_what_to_do(send):
    response, _ = send("tkb.xlsx", b"not a zip")
    assert response.status_code == 422 and "lưu lại thành .xlsx" in response.json()["detail"]
    with patch.object(timetable, "put_in_place", side_effect=PermissionError()):
        response, _ = send("tkb.xlsx", xlsx([HEADER, *rows()]))
    assert response.status_code == 503 and "đóng Excel" in response.json()["detail"]
    assert kept() == []  # no half-written file left


def test_the_file_name_cannot_leave_the_folder():
    path = timetable.save_upload("..\\..\\a:b?.csv", b"x", [])
    assert path.parent == timetable.FOLDER and path.name == "a_b.csv" and os.listdir(timetable.FOLDER) == ["a_b.csv"]


def old_file(name):
    return gzip.decompress((Path(__file__).parent / "files" / f"{name}.gz").read_bytes())


@pytest.mark.parametrize("name, words", [("old.doc", "Điều kiện xét tốt nghiệp"), ("old.ppt", "[Slide 1]\nChương 2: Mạng")])
def test_a_document_sent_in_a_plain_chat_is_read_and_not_kept(send, name, words):
    response, session = send(name, old_file(name), "application/octet-stream")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["saved_to_project"] is False and body["timetable"] is None and kept() == []
    assert words in chat_store.attachment_text(session, body["attachment_id"])


def test_an_old_excel_timetable_is_kept_as_csv(send):
    page = "<table>" + "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in [HEADER, *rows()]) + "</table>"
    response, _ = send("tkb.xls", page.encode(), "application/octet-stream")
    assert response.json()["timetable"] == {"name": "tkb_20261.csv", "term": "20261", "classes": 400} and kept() == ["tkb_20261.csv"]
