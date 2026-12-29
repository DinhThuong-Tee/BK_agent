"""Where a cited passage is in its original (source_anchor.py) and the source panel's document (retrieval/sources.py)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.skill_runtime.student_qa.regulations import source_anchor
from app.skill_runtime.student_qa.regulations.source_anchor import locate
from app.skill_runtime.student_qa.retrieval import sources

PAGE_URL = "https://ctsv.hust.edu.vn/so-tay-sv/101/dang-ky"
PDF_URL = "https://ctt.hust.edu.vn/Upload/qd.pdf"


def snapshot(root: Path, sid: str, url: str, text: str, kind: str = "html") -> None:
    folder = root / sid
    folder.mkdir(parents=True)
    (folder / "meta.json").write_text("﻿" + json.dumps({"url": url}), encoding="utf-8")  # some have a BOM
    (folder / "extracted.txt").write_text(text, encoding="utf-8")
    (folder / f"source.{kind}").write_bytes(b"x")


PASSAGE = """## Điều 3 — Hướng dẫn: Đăng ký

> Nguồn: hd-x; DA_DOI_CHIEU.

1. **Sinh viên** đăng ký tham gia Ban cán sự lớp trên cổng thông tin trước ngày 15/9.
2. Lớp trưởng tổng hợp danh sách và gửi về Ban Công tác sinh viên - phòng 105.
"""


def test_a_web_page_gets_a_text_fragment_from_the_original_words(tmp_path):
    snapshot(tmp_path, "hd-x", PAGE_URL, "Tiêu đề\nSinh viên đăng ký tham gia Ban cán sự lớp trên cổng thông tin, "
             "trước ngày 15/9.\nLớp trưởng tổng hợp danh sách và gửi về Ban Công tác sinh viên - phòng 105.\nHết.\n")
    anchor = locate("hd-x", PAGE_URL, PASSAGE, tmp_path)
    assert anchor is not None and anchor.page is None
    start, end = anchor.url.split("#:~:text=")[1].split(",")
    from urllib.parse import unquote
    assert unquote(start) == "Sinh viên đăng ký tham gia Ban cán"  # START_WORDS of the original's text, without **
    assert unquote(end) == "Công tác sinh viên - phòng 105"  # END_WORDS words, punctuation kept
    assert "-" not in end and "%2D" in end  # "-" is fragment syntax
    assert anchor.url.startswith(PAGE_URL + "#:~:text=")


def test_no_anchor_unless_the_words_are_in_that_original(tmp_path):
    snapshot(tmp_path, "hd-x", PAGE_URL, "Một trang khác hẳn, không có câu nào của đoạn này cả.\n")
    assert locate("hd-x", PAGE_URL, PASSAGE, tmp_path) is None
    snapshot(tmp_path, "hd-y", PAGE_URL + "/khac", "Sinh viên đăng ký tham gia Ban cán sự lớp trên cổng thông tin\n")
    assert locate("hd-y", PAGE_URL, PASSAGE, tmp_path) is None  # the snapshot is of another URL
    assert locate("hd-z", PAGE_URL, PASSAGE, tmp_path) is None  # no snapshot
    assert locate("../hd-x", PAGE_URL, PASSAGE, tmp_path) is None
    assert locate(None, PAGE_URL, PASSAGE, tmp_path) is None


def test_a_bundle_of_several_files_gives_no_anchor(tmp_path):
    snapshot(tmp_path, "hd-x", PAGE_URL, "===== FILE 1: a.pdf =====\nSinh viên đăng ký tham gia Ban cán sự lớp trên "
             "cổng thông tin\n")
    assert locate("hd-x", PAGE_URL, PASSAGE, tmp_path) is None


def test_a_fragment_term_stays_on_one_line_of_the_original(tmp_path):
    snapshot(tmp_path, "hd-x", PAGE_URL, "Sinh viên đăng ký tham gia\nBan cán sự lớp trên cổng thông tin\n")
    anchor = locate("hd-x", PAGE_URL, "Sinh viên đăng ký tham gia Ban cán sự lớp trên cổng thông tin", tmp_path)
    assert anchor is not None and anchor.url.endswith("text=Sinh%20vi%C3%AAn%20%C4%91%C4%83ng%20k%C3%BD%20tham%20gia")


def test_a_pdf_gets_its_page_and_a_direct_link_jumps_to_it(tmp_path):
    text = ("===== PDF page 1 =====\nQUYẾT ĐỊNH\n===== PDF page 2 =====\nSinh viên đăng ký tham gia Ban cán sự lớp "
            "trên cổng thông tin trước ngày 15/9.\n")
    snapshot(tmp_path, "qd-x", PDF_URL, text, "pdf")
    assert locate("qd-x", PDF_URL, PASSAGE, tmp_path) == source_anchor.Anchor(PDF_URL + "#page=2", 2)
    drive = "https://drive.google.com/file/d/abc/view"
    snapshot(tmp_path, "qd-y", drive, text, "pdf")
    assert locate("qd-y", drive, PASSAGE, tmp_path) == source_anchor.Anchor(None, 2)  # Drive: the panel says page 2
    snapshot(tmp_path, "qd-z", PDF_URL, "QUYẾT ĐỊNH\fTrang hai\fSinh viên đăng ký tham gia Ban cán sự lớp trên cổng",
             "pdf")
    assert locate("qd-z", PDF_URL, PASSAGE, tmp_path).page == 3
    snapshot(tmp_path, "qd-w", PDF_URL, "Sinh viên đăng ký tham gia Ban cán sự lớp trên cổng", "pdf")
    assert locate("qd-w", PDF_URL, PASSAGE, tmp_path) is None  # no page known: the PDF opens as before


# --- the source panel's document ------------------------------------------------------------------------------

@pytest.mark.parametrize("kind", ["html", "pdf"])
def test_the_packaged_regulations_say_what_the_original_was(tmp_path, kind):
    text = "===== PDF page 3 =====\n" if kind == "pdf" else ""
    url = PDF_URL if kind == "pdf" else PAGE_URL
    snapshot(tmp_path, "hd-x", url, text + "Sinh viên đăng ký tham gia Ban cán sự lớp trên cổng thông tin trước ngày 15/9.\n", kind)
    kept = locate("hd-x", url, PASSAGE, tmp_path)
    (tmp_path / "hd-x" / f"source.{kind}").unlink()
    source_anchor._read.cache_clear()
    assert kept is not None and locate("hd-x", url, PASSAGE, tmp_path) is None
    (tmp_path / "hd-x" / "meta.json").write_text(json.dumps({"url": url, "original": kind}), encoding="utf-8")
    source_anchor._read.cache_clear()
    assert locate("hd-x", url, PASSAGE, tmp_path) == kept


def corpus(root: Path) -> Path:
    root.mkdir()
    (root / "kb_02_dang_ky__qd-x_01.md").write_text(
        "# HUST — Đăng ký\n\n## Điều 7 — QĐ X: Đăng ký học phần\n\n> Văn bản: QĐ X.\n\n1. Sinh viên đăng ký học phần "
        "theo kế hoạch của Trường mỗi học kỳ.\n", encoding="utf-8")
    (root / "kb_01_quy_che__qd-x_01.md").write_text(
        "# HUST — Quy chế\n\n## Điều 1 — QĐ X: Phạm vi điều chỉnh\n\n1. Quy chế này quy định về đào tạo đại học "
        "chính quy.\n\n## Điều 2 — QĐ X: Đối tượng áp dụng\n\nÁp dụng với sinh viên đại học chính quy của Trường.\n",
        encoding="utf-8")
    (root / "kb_01_quy_che__qd-y_01.md").write_text(
        "## Điều 1 — QĐ Y: Văn bản khác\n\nKhông thuộc tài liệu đang xem, phải bị loại khỏi khung nguồn.\n",
        encoding="utf-8")
    return root


def test_the_document_is_every_file_of_the_source_in_article_order(tmp_path):
    root = corpus(tmp_path / "input")
    document = sources.source_document("kb_02_dang_ky__qd-x_01.md", "kb_02_dang_ky__qd-x_01:1:0", root)
    assert [item.section for item in document.passages] == [
        "Điều 1 — QĐ X: Phạm vi điều chỉnh", "Điều 2 — QĐ X: Đối tượng áp dụng", "Điều 7 — QĐ X: Đăng ký học phần"]
    assert document.focus == "kb_02_dang_ky__qd-x_01:1:0"
    cited = document.passages[2].text
    assert cited.startswith("1. Sinh viên đăng ký học phần") and "Văn bản:" not in cited and "#" not in cited
    assert (document.before, document.after) == (0, 0)


def test_a_passage_no_longer_in_the_corpus_opens_the_document_without_focus(tmp_path):
    root = corpus(tmp_path / "input")
    document = sources.source_document("kb_02_dang_ky__qd-x_01.md", "kb_02_dang_ky__qd-x_01:9:0", root)
    assert document.focus is None and len(document.passages) == 3


@pytest.mark.parametrize("name", ["../app/main.py", "kb_../x.md", "kb_khong_co.md", "kb_a/b.md", "x.md",
                                  "kb_01_quy_che__qd-x_01.md/../kb_01_quy_che__qd-y_01.md"])
def test_only_a_corpus_file_name_is_accepted(tmp_path, name):
    root = corpus(tmp_path / "input")
    with pytest.raises(HTTPException) as error:
        sources.source_document(name, None, root)
    assert error.value.status_code == 404


def test_a_long_document_is_sent_around_the_cited_passage(tmp_path, monkeypatch):
    root = tmp_path / "input"
    root.mkdir()
    body = "\n\n".join(f"## Điều {n} — QĐ Z: Mục {n}\n\nNội dung của điều {n} đủ dài để thành một đoạn riêng."
                       for n in range(1, 21))
    (root / "kb_01_quy_che__qd-z_01.md").write_text(body, encoding="utf-8")
    monkeypatch.setattr(sources, "MAX_PASSAGES", 6)
    document = sources.source_document("kb_01_quy_che__qd-z_01.md", "kb_01_quy_che__qd-z_01:9:0", root)
    assert [item.section.split(" —")[0] for item in document.passages] == [f"Điều {n}" for n in range(7, 13)]  # :9:0 is Điều 10
    assert (document.before, document.after) == (6, 8)


def test_the_route_answers_and_refuses_another_site():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    assert client.get("/v1/sources/document", params={"source": "../app/main.py"}).status_code == 404
    refused = client.get("/v1/sources/document", params={"source": "kb_x.md"}, headers={"Origin": "https://evil.example"})
    assert refused.status_code == 403


def test_the_desktop_shell_opens_an_anchor_link_whole():
    from desktop.bridge import DesktopApi

    opened = []
    link = PAGE_URL + "#:~:text=Sinh%20vi%C3%AAn,ph%C3%B2ng%20105"
    assert DesktopApi(opener=opened.append).open_external(link) is True
    assert opened == [link]  # the fragment reaches the system browser
