"""The student's own Excel, PDF, CSV or TXT file in a skill's script, and a written one for «Lưu về máy»: only the file the
card names, only for that run, four types, 8 MB, and nothing saved without the Save dialog (owner, 2026-12-28)."""
import base64
import io
import json
import zipfile
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core import user_files
from app.core.skills import api as skills_api
from app.core.skills.api import UserFile
from app.main import app
from app.skill_runtime.custom_skills import libraries, sandbox, skills
from tests.agent.fake_writer import deciding
from tests.skill_system.test_standard_skill_scripts import INSTALLED, allow, card, install

SESSION = "66666666-6666-4666-8666-666666666666"
FILES = {"SKILL.md": """---
name: csv-stats
description: Work on Excel and PDF files. Use for totals.
---
Run `python scripts/sheet.py in.xlsx out.xlsx` or `python scripts/pages.py in.pdf`.
""", "scripts/sheet.py": '''"""Add a total row to every sheet."""
import sys
import openpyxl
if __name__ == "__main__":
    book = openpyxl.load_workbook(sys.argv[1])
    for sheet in book:
        total = sum(row[1] for row in sheet.iter_rows(min_row=2, values_only=True))
        sheet.append(["Tổng", total])
        print(sheet.title, total)
    book.save(sys.argv[2])
''', "scripts/pages.py": '''"""Keep the first page of a PDF."""
import sys
import pypdf
if __name__ == "__main__":
    reader, writer = pypdf.PdfReader(sys.argv[1]), pypdf.PdfWriter()
    writer.add_page(reader.pages[0])
    writer.write("trang-1.pdf")
    print("pages", len(reader.pages))
''', "scripts/look.py": '''"""List the folder."""
import os
if __name__ == "__main__":
    print(sorted(name for name in os.listdir(".") if "." in name))
'''}


def workbook(sheets=(("Kỳ 1", ((3,), (4.5,))), ("Kỳ 2", ((10,),))), extra=()):
    """A real .xlsx written by hand (the app has no openpyxl)."""
    output = io.BytesIO()
    main = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    package = "http://schemas.openxmlformats.org/package/2006"
    kind = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as book:
        numbers = range(1, len(sheets) + 1)
        book.writestr("[Content_Types].xml", f'<Types xmlns="{package}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                      f'<Override PartName="/xl/workbook.xml" ContentType="{kind}.sheet.main+xml"/>'
                      + "".join(f'<Override PartName="/xl/worksheets/sheet{n}.xml" ContentType="{kind}.worksheet+xml"/>' for n in numbers) + "</Types>")
        book.writestr("_rels/.rels", f'<Relationships xmlns="{package}/relationships"><Relationship Id="rId1" Type="{office}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        book.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="{package}/relationships">' + "".join(
            f'<Relationship Id="rId{n}" Type="{office}/worksheet" Target="worksheets/sheet{n}.xml"/>' for n in numbers) + "</Relationships>")
        book.writestr("xl/workbook.xml", f"<workbook {main}><sheets>" + "".join(
            f'<sheet name="{title}" sheetId="{n}" r:id="rId{n}"/>' for n, (title, _) in enumerate(sheets, 1)) + "</sheets></workbook>")
        for n, (_, rows) in enumerate(sheets, 1):
            cells = "".join(f'<row r="{r}"><c r="A{r}" t="inlineStr"><is><t>Môn {r}</t></is></c><c r="B{r}"><v>{value}</v></c></row>'
                            for r, (value,) in enumerate(rows, 2))
            book.writestr(f"xl/worksheets/sheet{n}.xml", f'<worksheet {main}><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Môn</t></is></c>'
                          f'<c r="B1" t="inlineStr"><is><t>Điểm</t></is></c></row>{cells}</sheetData></worksheet>')
        for name in extra:
            book.writestr(name, "x")
    return output.getvalue()


def pdf(pages=2):
    kids = " ".join(f"{3 + n} 0 R" for n in range(pages))
    objects = ["<</Type/Catalog/Pages 2 0 R>>", f"<</Type/Pages/Kids[{kids}]/Count {pages}>>",
               *("<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>" for _ in range(pages))]
    body, places = b"%PDF-1.4\n", []
    for number, text in enumerate(objects, 1):
        places.append(len(body))
        body += f"{number} 0 obj{text}endobj\n".encode()
    table = f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n" + "".join(f"{place:010d} 00000 n \n" for place in places)
    return body + f"{table}trailer<</Size {len(objects) + 1}/Root 1 0 R>>\nstartxref\n{len(body)}\n%%EOF".encode()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def nothing_kept(monkeypatch):
    monkeypatch.setattr(user_files, "_kept", {})


@pytest.fixture
def runtime(monkeypatch):
    if not (INSTALLED / sandbox.VERSION / sandbox.ZLIB_WASM).is_file():
        pytest.skip("the Python with zlib is not built on this computer")
    monkeypatch.setattr(sandbox, "RUNTIME_ROOT", INSTALLED)
    if not libraries.folder().is_dir():
        pytest.skip("the pinned libraries are not installed on this computer")


def wants(script, name, *args):
    return json.dumps({"skill": "csv-stats", "run_script": script,
                       "input": {"args": [name, *args], "files": [{"name": name, "from": "original"}]}})


def ask(answer, original=None):
    with patch("app.core.models.llm.model_ready", return_value=True), patch("app.core.models.llm.make_client"), \
         patch("app.core.models.llm.first_answer", return_value=(answer, None)) as first:
        result = skills.execute_skills(["csv-stats"], "Cộng điểm", "manual", "test", attachment="Môn,Điểm" if original else "", original=original)
    return result, "\n".join(message["content"] for message in first.call_args.kwargs["messages"])


def written(client, action, index, **change):
    return client.post(f"/v1/skills/script-runs/{action['plan_id']}/file", json={"nonce": action["nonce"], "index": index, **change})


# The rule for both ways ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name,data,expected", [
    ("a.xlsx", workbook(), None), ("A.PDF", pdf(), None), ("a.csv", "tên,điểm\n".encode(), None), ("a.txt", b"x", None),
    ("a.xlsm", workbook(), "chỉ nhận"), ("a.exe", b"MZ", "chỉ nhận"), ("a.docx", b"PK", "chỉ nhận"), ("xlsx", b"x", "chỉ nhận"),
    ("a.xlsx", b"MZ\x90", "không phải tệp Excel"), ("a.xlsx", b"PK\x03\x04rest", "không phải tệp Excel"),
    ("a.xlsx", workbook(extra=("xl/vbaProject.bin",)), "macro"), ("a.pdf", b"<html>", "không phải tệp PDF"),
    ("a.csv", b"\xff\xfea\x00", "UTF-8"), ("a.txt", b"a\x00b", "không phải tệp"), ("a.txt", b"", "rỗng"),
    ("a.txt", b"x" * (user_files.MAX_FILE + 1), "quá 8 MB"),
])
def test_only_four_types_of_the_right_content_and_size(name, data, expected):
    why = user_files.problem(name, data)
    assert why is None if expected is None else expected in why, why


def test_kept_files_end_with_the_hour_the_conversation_and_the_room(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(user_files.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(user_files, "MAX_KEPT", 10)
    file = UserFile("a.txt", 6, b"123456")
    user_files.keep("s1", "a", file)
    assert user_files.get("s1", "a") == file and user_files.get("s2", "a") is None
    user_files.keep("s2", "b", file)
    assert user_files.get("s1", "a") is None and user_files.get("s2", "b") == file  # the oldest made room
    user_files.forget("s2")
    assert user_files.get("s2", "b") is None
    user_files.keep("s1", "c", file)
    now[0] += user_files.KEPT_SECONDS
    assert user_files.get("s1", "c") is None
    user_files.purge()
    assert user_files._kept == {}


# Into the script -------------------------------------------------------------------------------------------------

def upload(client, name, data, kind="application/octet-stream"):
    response = client.post("/v1/chat/attachments", params={"session_id": SESSION}, content=data,
                           headers={"Content-Type": kind, "X-Filename": name})
    assert response.status_code == 200, response.text
    return response.json()["attachment_id"]


def test_the_chat_keeps_the_original_and_only_the_card_hands_it_over(client):
    install(client, FILES)
    data = workbook()
    attachment = upload(client, "diem.xlsx", data)
    assert user_files.get(SESSION, attachment).data == data
    with patch("app.core.models.llm.model_ready", return_value=True), patch("app.core.models.llm.make_client"), \
         patch("app.core.models.llm.first_answer", return_value=(wants("look", "in.xlsx"), None)) as first, \
         patch.object(sandbox, "run") as run, deciding(("use_user_skill", {"skill_id": "csv-stats"})):
        response = client.post("/v1/chat", json={"question": "Dùng csv-stats cộng điểm trong tệp này", "session_id": SESSION,
                                                 "attachment_id": attachment, "request_id": "77777777-7777-4777-8777-777777777777"})
    action = next(item for item in response.json()["actions"] if item["type"] == "script_run")
    (shown,) = action["input"]["files"]
    assert "diem.xlsx" in shown["origin"] and "bản gốc" in shown["origin"] and shown["size"] == len(data) and shown["content"] == ""
    run.assert_not_called()
    sent = "\n".join(message["content"] for message in first.call_args.kwargs["messages"])
    assert '"from": "original"' in sent and f"{len(data)} byte" in sent and "diem.xlsx" not in sent  # the name stays here
    assert skills_api.ORIGINAL.get() is None
    assert client.delete(f"/v1/chat/sessions/{SESSION}").status_code == 200
    assert user_files.get(SESSION, attachment) is None


def test_other_types_are_not_kept(client):
    upload(client, "ghi-chu.md", b"# x", "text/markdown")
    assert user_files._kept == {}


@pytest.mark.parametrize("original,expected", [
    (None, "đính kèm lại"), (UserFile("to.xlsx", 9_000_000, b"", "tệp quá 8 MB"), "quá 8 MB"), (UserFile("a.pdf", 3, b"%PDF-"), "là .pdf")])
def test_a_file_that_cannot_go_in_is_said_and_nothing_waits(client, original, expected):
    install(client, FILES)
    result, _ = ask(wants("look", "in.xlsx"), original)
    assert card(result) is None and expected in result.answer


def test_excel_goes_in_whole_and_the_result_is_saved_only_from_the_card(client, runtime):
    install(client, FILES)
    action = card(ask(wants("sheet", "in.xlsx", "out.xlsx"), user_files.checked("diem.xlsx", workbook()))[0])
    response, _ = allow(client, action)
    body = response.json()
    assert body["status"] == "ok", body
    (made,) = body["files"]  # the original itself was not changed, so it is not offered
    assert (made["name"], made["content"], made["save"], made["save_problem"]) == ("out.xlsx", None, 0, None)
    data = written(client, action, 0).content
    with zipfile.ZipFile(io.BytesIO(data)) as book:  # both sheets, not only the first one the chat reads
        assert b"<v>7.5</v>" in book.read("xl/worksheets/sheet1.xml") and book.read("xl/worksheets/sheet2.xml").count(b"<v>10</v>") == 2
    assert written(client, action, 1).status_code == 404 and written(client, action, 0, nonce="khac").status_code == 404
    assert written(client, action, 0, session_id=SESSION).status_code == 404
    assert client.post(f"/v1/skills/script-runs/{action['plan_id']}/file", json={"nonce": action["nonce"], "index": 0},
                       headers={"Origin": "https://evil.example"}).status_code == 403


def test_the_next_run_does_not_get_the_original_unless_its_card_names_it(client, runtime):
    install(client, FILES)
    original = user_files.checked("bao-cao.pdf", pdf())
    first = card(ask(wants("pages", "in.pdf"), original)[0])
    look = json.dumps({"run_script": "look", "input": {"args": []}})
    response, _ = allow(client, first, look)
    (made,) = response.json()["files"]
    assert (made["name"], made["save"], made["content"], first["input"]["files"][0]["content"]) == ("trang-1.pdf", 0, None, "")
    following = response.json()["next"]
    assert following["carried"] == ["trang-1.pdf"]
    response, sent = allow(client, following, wants("pages", "in.pdf"))
    assert "'SKILL.md', 'trang-1.pdf']" in sent and "in.pdf" not in sent.split("lần 2/5")[1]
    again = response.json()["next"]  # asked for once more: named on its own card
    assert "bao-cao.pdf" in again["input"]["files"][0]["origin"]
    assert allow(client, again)[0].json()["status"] == "ok"


@pytest.mark.parametrize("name,original,whole", [
    ("in.xlsx", user_files.checked("d.xlsx", workbook()), True), ("in.csv", user_files.checked("d.csv", b"a,b\n" * 9000), True),
    ("in.csv", user_files.checked("d.xlsx", workbook()), False), ("in.csv", UserFile("d.csv", 9, b"", "tệp quá 8 MB"), False)])
def test_attachment_under_the_files_own_suffix_is_the_file_itself(client, name, original, whole):
    install(client, FILES)
    (shown,) = card(ask(wants("look", name).replace('"original"', '"attachment"'), original)[0])["input"]["files"]
    assert ("bản gốc" in shown["origin"], "size" in shown) == (whole, whole) and (whole or shown["content"] == "Môn,Điểm")


def test_text_never_goes_under_an_excel_or_pdf_name(client):
    install(client, FILES)
    result, _ = ask(wants("look", "in.pdf").replace('"original"', '"attachment"'), UserFile("a.xlsx", 9, b"", "tệp Excel có macro"))
    assert card(result) is None and "macro" in result.answer


# Out of the script -----------------------------------------------------------------------------------------------

def test_a_written_file_of_another_type_or_content_has_no_button(client):
    install(client, FILES)
    result = sandbox.RunResult("ok", 0, "xong", "", 0.1, {
        "out/ket-qua.csv": "a,b\n".encode(), "gia.xlsx": b"MZ\x90", "trang.html": b"<p>", "virus.exe": b"MZ"})
    action = card(ask(json.dumps({"run_script": "look", "input": {"args": []}}))[0])
    with patch.object(sandbox, "ensure_runtime"), patch.object(libraries, "ensure", return_value=None), \
         patch.object(sandbox, "run", return_value=result):
        body = allow(client, action)[0].json()
    assert [item["save"] for item in body["files"]] == [0, None, None, None]
    assert "không phải tệp Excel" in body["files"][1]["save_problem"] and "chỉ nhận" in body["files"][3]["save_problem"]
    assert written(client, action, 0).content == b"a,b\n" and written(client, action, 1).status_code == 404
    assert [file.name for _, file in user_files._kept.values()] == ["ket-qua.csv"]


def encoded(data):
    return base64.b64encode(data).decode()


def test_the_window_saves_where_the_student_picks_and_marks_it_as_from_outside(tmp_path):
    from desktop import bridge
    target, asked = tmp_path / "chon.xlsx", []
    api = bridge.DesktopApi(ask_save_path=lambda name: asked.append(name) or str(target))
    assert api.save_file("../ket-qua.xlsx", encoded(workbook())) == {"path": str(target), "error": ""}
    assert asked == ["ket-qua.xlsx"] and target.read_bytes() == workbook()
    try:
        assert "ZoneId=3" in open(f"{target}:Zone.Identifier", encoding="ascii").read()
    except OSError:
        pytest.skip("this drive keeps no such marks")


def test_the_window_refuses_other_files_and_a_changed_suffix(tmp_path):
    from desktop import bridge
    asked = []
    api = bridge.DesktopApi(ask_save_path=lambda name: asked.append(name) or str(tmp_path / "x.bat"))
    for name, data in (("a.exe", encoded(b"MZ")), ("a.xlsx", encoded(b"MZ")), ("a.txt", "không phải base64"), ("a.txt", 5)):
        assert api.save_file(name, data)["error"] and not asked
    assert "đuôi .txt" in api.save_file("a.txt", encoded(b"x"))["error"] and asked == ["a.txt"]
    assert not list(tmp_path.glob("*.bat*"))
    assert bridge.DesktopApi(ask_save_path=lambda name: None).save_file("a.txt", encoded(b"x")) == {"path": "", "error": ""}
    assert "đang mở" in bridge.DesktopApi(ask_save_path=lambda name: str(tmp_path / "khong-co" / "a.txt")).save_file("a.txt", encoded(b"x"))["error"]
    assert bridge._file_types("a.xlsx") == ("Tệp Excel (*.xlsx)",)
