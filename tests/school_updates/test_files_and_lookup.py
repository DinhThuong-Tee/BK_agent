"""The Office files of a school page (school_updates/files.py) and a student number looked up in them (lookup.py)."""
from __future__ import annotations

import io
import zipfile

import pytest

from app.core.documents.ooxml import Unreadable
from app.schemas import ChatResponse, RetrievalMode, RetrievalStatus
from app.skill_runtime.student_qa import agent_tools
from app.skill_runtime.student_qa.school_updates import catalog, extract, files, lookup, store

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
M = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
LIST = "https://hust.edu.vn/uploads/danh-sach.xlsx"
PAGE = "https://hust.edu.vn/vi/hoc-bong-1.html"


def packed(**parts: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        for name, xml in parts.items():
            archive.writestr(name, xml)
    return out.getvalue()


def words(text: str) -> str:
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


def word(body: str) -> bytes:
    return packed(**{"word/document.xml": f"<w:document {W}><w:body>{body}</w:body></w:document>"})


def excel(*rows: list) -> bytes:
    cells = "".join("<row>" + "".join(
        f'<c r="{chr(65 + at)}{number}"><v>{value}</v></c>' if isinstance(value, int) else
        f'<c r="{chr(65 + at)}{number}" t="inlineStr"><is><t>{value}</t></is></c>' for at, value in enumerate(row)) + "</row>"
        for number, row in enumerate(rows, 1))
    return packed(**{
        "xl/workbook.xml": f'<workbook {M} xmlns:r="{R}"><sheets><sheet name="A" sheetId="1" r:id="r1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                                      f'<Relationship Id="r1" Type="{R}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": f"<worksheet {M}><sheetData>{cells}</sheetData></worksheet>"})


def test_word_keeps_its_tables_as_rows():
    cells = lambda *texts: "<w:tr>" + "".join(f"<w:tc>{words(text)}</w:tc>" for text in texts) + "</w:tr>"  # noqa: E731
    text, scanned = files.text(word(words("Điều 1. Hồ sơ") + f"<w:tbl>{cells('Loại', 'Mức')}{cells('A | B', '5.000.000')}</w:tbl>" + words("Nơi nhận")))
    assert not scanned and text == "Điều 1. Hồ sơ\n\n| Loại | Mức |\n| --- | --- |\n| A / B | 5.000.000 |\n\nNơi nhận"


def test_excel_is_a_table_under_its_title_with_whole_numbers():
    text, _ = files.text(excel(["DANH SÁCH"], ["STT", "MSSV", "Ngành"], [1, 202512270, "Toán tin"]))
    assert text == "DANH SÁCH\n\n| STT | MSSV | Ngành |\n| --- | --- | --- |\n| 1 | 202512270 | Toán tin |"


@pytest.mark.parametrize("data", [b"<html>login</html>", b"PK\x03\x04broken", packed(**{"a.txt": "x"}), b"\x89PNG", b""])
def test_anything_else_is_refused_with_the_reason(data):
    assert files.kind(data) == ""
    with pytest.raises(Unreadable, match="cần đăng nhập"):
        files.text(data)


def test_a_broken_office_file_says_why():
    with pytest.raises(Unreadable):
        files.text(packed(**{"word/document.xml": "<w:document"}))
    with pytest.raises(Unreadable):
        files.text(packed(**{"xl/workbook.xml": "<workbook"}))


def test_a_very_long_file_is_cut_between_rows(monkeypatch):
    monkeypatch.setattr(files, "MAX_CHARS", 200)
    text, _ = files.text(excel(["STT", "MSSV"], *([number, 202500000 + number] for number in range(50))))
    assert text.endswith(files.CUT) and text.removesuffix(files.CUT).endswith(" |")


def test_a_page_offers_its_office_files_too():
    page = extract.parse('<a href="/uploads/mau-don.docx">tại đây</a><a href="/uploads/ds.xls">Danh sách</a><a href="/a.zip">nén</a>')
    assert [(item.name, item.url.rsplit("/", 1)[-1]) for item in catalog._attachments(page, PAGE)] == [("mau-don.docx", "mau-don.docx"), ("Danh sách", "ds.xls")]


def test_a_link_that_says_only_here_is_named_after_its_file_or_numbered():
    drive = "https://drive.google.com/file/d/abc/view"
    page = extract.parse(f'<a href="/uploads/don.doc">Xem tại đây.</a><a href="{drive}">TẠI ĐÂY</a><a href="{drive}2">Tại đây là danh sách</a>')
    assert [item.name for item in catalog._attachments(page, PAGE)] == ["don.doc", "Tệp đính kèm 2", "Tại đây là danh sách"]


@pytest.fixture
def listed(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "FOLDER", tmp_path / "user_corpus")
    rows = files.text(excel(["STT", "MSSV", "Ngành"], [1, 202512270, "Toán tin"], [2, 202512271, "Vật lý"]))[0]
    text = extract.passages("Kết quả học bổng", f"Thông báo\n\n{extract.ATTACHMENT}Danh sách nhận\n\n{rows}", "chưa đối chiếu")
    store.add(PAGE, text, {"title": "Kết quả học bổng", "date": "2026-12-04", "attachments": ["Danh sách nhận"], "files": [LIST],
                           "unread": [], "reader": store.READER})


@pytest.mark.parametrize("question, codes", [
    ("Mã số 202512270 có trong danh sách học bổng không?", ["202512270"]),
    ("20260007d co duoc nhan hoc bong khong", ["20260007D"]),
    ("MSSV 20221234, em hỏi điều kiện bảo lưu", []),  # not about a list
    ("20221234@sis.hust.edu.vn có trong danh sách không", []),
    ("lớp 123456 có trong danh sách không", []), ("ngày 2026-12-31 có học bổng không", [])])
def test_which_numbers_a_question_asks_about(question, codes):
    assert lookup.codes(question) == codes


def test_the_row_of_the_number_is_shown_with_its_file(listed):
    found = lookup.report("Mã số 202512270 có trong danh sách học bổng không?")
    assert found.found and found.links == [LIST]
    assert f"[Danh sách nhận]({LIST}), bài «Kết quả học bổng» (04/12/2026): `1 · 202512270 · Toán tin`" in found.text
    assert "202512271" not in found.text  # nobody else's row


def test_a_number_that_is_not_there_is_no_verdict(listed):
    store.add("https://hust.edu.vn/cu.html", "## a\n\nnội dung\n", {"title": "Cũ"})
    found = lookup.report("20251227 có trong danh sách không?")  # the start of a listed number is not it
    assert not found.found and "chưa phải là kết luận" in found.text and "1 bài bạn thêm trước đây" in found.text


def test_nothing_is_said_without_a_number_or_a_document(tmp_path, monkeypatch, listed):
    assert lookup.report("Điều kiện học bổng là gì?") is None
    monkeypatch.setattr(store, "FOLDER", tmp_path / "none")
    assert lookup.report("202512270 có trong danh sách không?") is None


def answered(monkeypatch, generated_by):
    seen = []

    def inner(goal, calls, attachment, previous):
        seen.append(goal)
        return ChatResponse(answer="Mức học bổng…", citations=[], generated_by=generated_by, links=["https://hust.edu.vn/x"], task_status="needs_information",
                            retrieval=RetrievalStatus(linear=False, graph=False, graph_message="", selected_mode=RetrievalMode.LINEAR, selection_reason=""))
    monkeypatch.setattr(agent_tools, "_answer_many", inner)
    return agent_tools.answer_many("202512270 có trong danh sách học bổng không?", []), seen


def test_the_app_writes_the_row_above_the_models_answer(listed, monkeypatch):
    result, seen = answered(monkeypatch, "deepseek")
    assert result.answer.startswith("**Tra mã số 202512270**") and result.answer.endswith("Mức học bổng…")
    assert result.links == [LIST, "https://hust.edu.vn/x"]
    assert "app đã tự tra mã số" in seen[0] and "Toán tin" not in seen[0]  # the model is not given the row


def test_the_row_replaces_a_refusal(listed, monkeypatch):
    result, _ = answered(monkeypatch, "no-retrieval")
    assert "Mức học bổng" not in result.answer and result.task_status == "done"


def test_the_apps_guard_leaves_the_row_as_it_is(listed):
    from app.core import guardrails

    text = lookup.report("202512270 có trong danh sách không?").text
    checked = guardrails.answer(text)
    assert "202512270 · Toán tin" in str(getattr(checked, "text", checked))


def test_a_chat_turn_answers_with_the_row_and_the_model_never_sees_the_number(listed, tmp_path, monkeypatch):
    from uuid import uuid4

    from fastapi.testclient import TestClient

    from app import chat_store
    from app.core.agent import runtime as agent_runtime
    from app.core.models import llm
    from app.core.settings import AppSettings
    from app.main import app
    from app.skill_runtime.student_qa import runtime_service
    from app.skill_runtime.student_qa.service import StudentAdvisoryService

    (tmp_path / "input").mkdir()
    (tmp_path / "input" / "kb_hoc_bong__hd-2026_01.md").write_text(
        "## Học bổng khuyến khích học tập\n\nSinh viên có trong danh sách học bổng được nhận theo học kỳ.\n", encoding="utf-8")
    service = StudentAdvisoryService(AppSettings(root=tmp_path, input_dir=tmp_path / "input", output_dir=tmp_path / "output",
                                                 graph_enabled=False, embedding_hybrid_enabled=False, linear_top_k=6))
    prompts = []
    monkeypatch.setattr(service, "_ask_model", lambda model, prompt: prompts.append(prompt) or "Học bổng xét theo học kỳ.")
    monkeypatch.setattr(llm, "model_ready", lambda *_, **__: True)
    monkeypatch.setattr(runtime_service, "service", service)
    monkeypatch.setattr(chat_store, "DB_PATH", tmp_path / "chat.db")
    monkeypatch.setattr(chat_store, "postgres_url", lambda: "")
    monkeypatch.setattr(agent_runtime, "decide", lambda context, timeout: agent_runtime.Decision(tool="finish", arguments={}) if context["observations"]
                        else agent_runtime.Decision(tool="search_regulations", arguments={"query": "mã số có trong danh sách học bổng không"}))
    for number, there in (("202512270", True), ("202500001", False)):  # the same search twice: the first row does not come back
        answer = TestClient(app).post("/v1/chat", json={"question": f"Mã số {number} có trong danh sách học bổng không?",
                                                        "session_id": str(uuid4()), "request_id": str(uuid4())}).json()["answer"]
        assert answer.startswith(f"**Tra mã số {number}**") and answer.endswith("Học bổng xét theo học kỳ.")
        assert ("202512270 · Toán tin" in answer) is there
    assert prompts and not any("202512270" in prompt.split("NGỮ CẢNH:")[0] or "202500001" in prompt for prompt in prompts)
