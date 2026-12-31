"""New documents of the school added by the student (app/skill_runtime/student_qa/school_updates/). No network: the
school's pages are stand-ins of ``web.fetch``."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.core import paths
from app.main import app
from app.skill_runtime.student_qa.regulations import search as regulations_search
from app.skill_runtime.student_qa.regulations.retrieval import LinearGraphRetriever
from app.skill_runtime.student_qa.regulations.source_labels import label
from app.skill_runtime.student_qa.retrieval.sources import source_document
from app.skill_runtime.student_qa.school_updates import catalog, extract, search, service, store, web

PAGE = "https://hust.edu.vn/vi/sinh-vien/hoc-bong/thong-bao-hoc-bong-trao-doi-2027-700001.html"
PDF = "https://hust.edu.vn/uploads/sys/quy-dinh-hb.pdf"
HTML = f"""<html><head><meta property="og:title" content="Thông báo học bổng trao đổi Nhật Bản 2027">
<meta property="article:modified_time" content="2026-12-28+0716:00:00"></head><body><nav><a href="/x.pdf">menu</a></nav>
<div id="news-bodyhtml"><p>Sinh viên nộp hồ sơ học bổng trao đổi Nhật Bản trước ngày 15/01/2027.</p>
<table><tr><th>Loại</th><th>Mức</th></tr><tr><td rowspan="2">Học bổng</td><td>5.000.000</td></tr><tr><td>7.500.000</td></tr></table>
<p><a href="/uploads/sys/quy-dinh-hb.pdf">tại đây</a> <a href="https://evil.example/a.pdf">khác</a></p></div></body></html>"""


@pytest.fixture(autouse=True)
def corpus(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "FOLDER", tmp_path / "user_corpus")
    for name in ("_cache", "_known", "_source", "_builder"):
        monkeypatch.setattr(search, name, None)
    monkeypatch.setattr(service, "GAP", 0)
    service.jobs.clear()
    official = tmp_path / "input"
    official.mkdir()
    (official / "kb_hoc_bong__hd-hoc-bong-2026_01.md").write_text(
        "## Học bổng khuyến khích học tập\n\nSinh viên được xét học bổng theo kết quả học tập và rèn luyện của học kỳ.\n",
        encoding="utf-8")
    (official / "kb_dao_tao__qd1-2025_01.md").write_text(
        "## Điều 16. Nghỉ học tạm thời\n\nSinh viên được xin nghỉ học tạm thời và bảo lưu kết quả đã học.\n", encoding="utf-8")
    return LinearGraphRetriever(official)


def pages(monkeypatch, found: dict[str, web.Fetched]):
    def fetch(url, **_):
        if url not in found:
            raise web.Refused("Trang của Trường trả lỗi 404.")
        return found[url]
    monkeypatch.setattr(web, "fetch", fetch)


def html(url, text):
    return web.Fetched(url, "text/html", text.encode())


@pytest.mark.parametrize("url", [
    "https://evil.example/a", "https://hust.edu.vn.evil.example/", "https://user@hust.edu.vn/", "file:///c:/x",
    "https://hust.edu.vn:8000/", "https://127.0.0.1/", "https://drive.google.com/file/d/abc/view",
    "https://evil.example\\@hust.edu.vn/"])
def test_only_the_schools_addresses_are_fetched(url):
    with pytest.raises(web.Refused):
        web.check(url)


def test_a_linked_file_may_be_on_drive_and_http_becomes_https():
    assert web.check("http://ctsv.hust.edu.vn/a#x") == "https://ctsv.hust.edu.vn/a"
    assert web.check("https://drive.google.com/file/d/abc/view", linked=True)
    assert web.check("https://storage.googleapis.com/hust-files/a.pdf", linked=True)
    with pytest.raises(web.Refused):
        web.check("https://storage.googleapis.com/other/a.pdf", linked=True)


def test_a_redirect_away_from_the_school_is_refused(monkeypatch):
    class Away:
        is_redirect, headers = True, {"location": "https://evil.example/"}

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    monkeypatch.setattr("requests.Session.request", lambda self, *a, **k: Away())
    with pytest.raises(web.Refused):
        web.fetch("https://hust.edu.vn/a")


def test_a_page_keeps_its_tables_and_only_its_own_attachments(monkeypatch):
    pages(monkeypatch, {PAGE: html(PAGE, HTML)})
    found = catalog.document(PAGE)
    assert (found.title, found.date) == ("Thông báo học bổng trao đổi Nhật Bản 2027", "2026-12-28")
    assert "| Loại | Mức |" in found.text and "| Học bổng | 7.500.000 |" in found.text
    assert [item.url for item in found.attachments] == [PDF] and "menu" not in found.text


def test_long_text_is_cut_between_lines_and_keeps_the_table_header():
    rows = "\n".join(f"| môn {number} | {number} tín chỉ |" for number in range(200))
    made = extract.passages("Văn bản", f"Điều 1. Danh sách\n| Môn | TC |\n| --- | --- |\n{rows}", "ghi chú")
    parts = made.split("## ")[1:]
    assert len(parts) > 1 and all("| Môn | TC |" in part and "> ghi chú" in part for part in parts)
    assert all(len(part) < extract.PASSAGE_CHARS + 300 for part in parts)


def test_adding_a_page_makes_it_searchable_and_marked_unchecked(monkeypatch, corpus):
    pages(monkeypatch, {PAGE: html(PAGE, HTML)})
    before = [hit.passage.id for hit in corpus.search("học bổng trao đổi Nhật Bản nộp hồ sơ", 5)]
    service.jobs[PAGE] = {"state": "waiting", "message": "", "title": "x"}
    service._work(PAGE, [])
    assert service.jobs == {}
    hits = search.own_passages(corpus, "học bổng trao đổi Nhật Bản nộp hồ sơ trước ngày nào")
    assert hits and "15/01/2027" in hits[0].passage.text and "Bạn tự thêm, chưa đối chiếu" in hits[0].passage.text
    assert [hit.passage.id for hit in corpus.search("học bổng trao đổi Nhật Bản nộp hồ sơ", 5)] == before
    source = hits[0].passage.source
    named = label(source)
    assert named.url == PAGE and not named.verified and "chưa đối chiếu" in named.title
    assert store.USER_NAME in regulations_search.context_header(source, hits[0].passage.section, hits[0].passage.text)
    shown = source_document(source, hits[0].passage.id)
    assert shown.focus == hits[0].passage.id and shown.url == PAGE


def test_an_unrelated_question_brings_none_of_them(corpus):
    store.add(PAGE, extract.passages("Thông báo học bổng Nhật Bản", "Nộp hồ sơ học bổng trước ngày 15/01/2027 tại phòng.", "n"), {})
    assert search.own_passages(corpus, "xin nghỉ học tạm thời bảo lưu kết quả") == []


class Meaning:
    """Stands for E5: texts about money for study are one direction, everything else the other."""
    dimension = 384

    def _vector(self, text):
        import numpy as np
        vector = np.zeros(self.dimension, dtype=np.float32)
        vector[0 if "học bổng" in text.lower() or "tiền" in text.lower() else 1] = 1
        return vector

    def encode_query(self, text):
        return self._vector(text)

    def encode_passages(self, texts):
        import numpy as np
        return np.asarray([self._vector(text) for text in texts], dtype=np.float32).reshape(len(texts), self.dimension)


def test_e5_finds_an_added_document_that_shares_no_word_with_the_question(corpus):
    import numpy as np
    model = Meaning()
    official = type("Index", (), {"vectors": model.encode_passages(["học bổng", "nghỉ học"])})()
    source = type("Source", (), {"ready_now": lambda self: (official, model)})()
    store.add(PAGE, extract.passages("Thông báo Nhật Bản", "Học bổng trao đổi: nộp hồ sơ trước ngày 15/01/2027.", "n"), {})
    question = "sinh viên muốn được cấp tiền thì làm sao"
    assert search.own_passages(corpus, question) == []  # BM25 alone does not find it
    search.own_passages(corpus, question, vectors=source)  # starts the encoding
    search._builder.join(10)
    hits = search.own_passages(corpus, question, vectors=source)
    assert [hit.score_kind for hit in hits] == ["rrf"] and "15/01/2027" in hits[0].passage.text
    assert search.own_passages(corpus, "xin nghỉ học tạm thời bảo lưu", vectors=source) == []
    assert np.load(store.FOLDER / search.INDEX_NAME)["vectors"].shape == (1, 384)
    store.remove(store.doc_id(PAGE))
    assert not (store.FOLDER / search.INDEX_NAME).exists()


def test_an_attachment_the_page_does_not_offer_is_refused(monkeypatch):
    pages(monkeypatch, {PAGE: html(PAGE, HTML)})
    service.jobs[PAGE] = {"state": "waiting", "message": "", "title": "x"}
    service._work(PAGE, ["https://hust.edu.vn/khac.pdf"])
    assert service.jobs[PAGE]["state"] == "failed" and store.ids() == []


def test_a_scan_is_read_from_its_pictures_and_says_so(monkeypatch):
    monkeypatch.setattr(extract.pdf, "pages", lambda data: 2)

    def no_text(data):
        raise extract.Unreadable(extract.pdf.SCANNED)

    monkeypatch.setattr(extract.pdf, "text", no_text)
    monkeypatch.setattr(extract.pdf, "picture", lambda data, number, width: b"png")
    monkeypatch.setattr(extract, "_read_picture", lambda picture: "QUYẾT ĐỊNH về học phí")
    text, scanned = extract.pdf_text(b"%PDF-")
    assert scanned and text.count("QUYẾT ĐỊNH") == 2


def test_without_vietnamese_ocr_the_scan_is_refused_with_what_to_do(monkeypatch):
    monkeypatch.setattr(extract.ocr, "_tesseract", lambda: "tesseract")
    monkeypatch.setattr(extract.ocr, "languages", lambda executable: "eng")
    monkeypatch.setattr(extract.ocr, "vision_configured", lambda: False)
    with pytest.raises(extract.Unreadable, match="công cụ đọc ảnh"):
        extract._read_picture(b"png")


def test_a_release_that_holds_it_removes_the_students_copy(monkeypatch, tmp_path):
    source = tmp_path / "corpus" / "data" / "corpus_sources" / "x"
    source.mkdir(parents=True)
    (source / "meta.json").write_text(json.dumps({"url": PAGE, "retrieved_on": "2027-02-01"}), encoding="utf-8")
    monkeypatch.setattr(paths, "CORPUS", tmp_path / "corpus")
    service._official.cache_clear()
    store.add(PAGE, "## a\n\nnội dung\n", {"title": "Cũ", "date": "2026-12-28"})
    newer = "https://ctsv.hust.edu.vn/so-tay-sv/7/moi"
    store.add(newer, "## a\n\nnội dung\n", {"title": "Mới hơn", "date": "2027-03-01"})
    assert service.drop_official() == ["Cũ"] and store.ids() == [store.doc_id(newer)]
    assert not service.in_regulations(PAGE, "2027-03-01")  # changed after the project copied it
    service._official.cache_clear()


def test_the_lists_and_a_failing_source(monkeypatch):
    rows = [{"DocumentID": "69", "Title": "Thủ tục học tập", "TypeDoc": "Sổ tay SV@HT", "Status": "1", "TimeCreate": "2026-12-29 09:00:00"},
            {"DocumentID": "1", "Title": "Logo", "TypeDoc": "Logo footer", "Status": "1"}]
    api = catalog.CTSV_API + "GetWebTitleLst"
    feed = list(catalog.FEEDS)[0]
    rss = f"<rss><channel><item><title>Học bổng &amp;#x002F; mới</title><link>{PAGE}</link><pubDate>Wed, 23 Dec 2026 23:12:45 GMT</pubDate></item></channel></rss>"
    pages(monkeypatch, {api: web.Fetched(api, "", json.dumps({"WebTitleLst": rows}).encode()), feed: web.Fetched(feed, "", rss.encode())})
    service.check()
    state = service.state()
    assert [item["title"] for item in state["items"]] == ["Thủ tục học tập", "Học bổng / mới"]
    assert len(state["errors"]) == 2 and not any(item["new"] for item in state["items"])


def test_the_page_routes(monkeypatch):
    pages(monkeypatch, {PAGE: html(PAGE, HTML)})
    client = TestClient(app)
    own = {"origin": "http://testserver"}
    assert client.get("/v1/school-updates").json()["added"] == []
    assert client.post("/v1/school-updates/preview", json={"url": PAGE}).json()["attachments"][0]["url"] == PDF
    assert client.post("/v1/school-updates/preview", json={"url": "https://evil.example/"}).status_code == 422
    assert client.post("/v1/school-updates/add", json={"url": PAGE}).status_code == 403  # no click of the page
    assert client.post("/v1/school-updates/add", json={"url": PAGE}, headers=own).status_code == 200
    service._worker.submit(lambda: None).result(timeout=30)
    added = client.get("/v1/school-updates").json()["added"]
    assert [item["url"] for item in added] == [PAGE]
    again = client.post("/v1/school-updates/preview", json={"url": PAGE}).json()
    assert again["added"] and again["chosen"] == [PDF]  # ticked, though it could not be read
    assert added[0]["attachments"] == [] and [file["url"] for file in added[0]["unread"]] == [PDF]
    assert client.post("/v1/school-updates/remove", json={"id": "../x"}, headers=own).status_code == 404
    assert client.post("/v1/school-updates/remove", json={"id": added[0]["id"]}, headers=own).json()["added"] == []


def test_a_page_that_only_carries_files_is_read_from_them_when_none_is_ticked(monkeypatch):
    link = "https://hust.edu.vn/b.pdf"
    bare = f'<html><body><article><a href="{PDF}">Quyết định học bổng</a><a href="{link}">Danh sách kèm theo</a></article></body></html>'
    pages(monkeypatch, {PAGE: html(PAGE, bare), PDF: web.Fetched(PDF, "application/pdf", b"%PDF-1.4")})  # the second fails
    monkeypatch.setattr(extract, "markdown", lambda node: "")
    monkeypatch.setattr(extract, "pdf_text", lambda data, tell: ("Nộp hồ sơ học bổng trước ngày 15/01/2027 tại phòng Công tác sinh viên.", False))
    service.jobs[PAGE] = {"state": "waiting", "message": "", "title": "x"}
    service._work(PAGE, [])
    assert service.jobs == {} and store.meta(store.ids()[0])["files"] == [PDF]


SECOND = "https://hust.edu.vn/uploads/danh-sach.pdf"
TWO = HTML.replace("<p><a", f'<p><a href="{SECOND}">Danh sách kèm theo</a> <a', 1)
READ = {b"%PDF-1": "Điều 3. Mức học bổng\nMức học bổng trao đổi là 7.500.000 đồng.", b"%PDF-2": "Điều 3. Danh sách\nNguyễn Văn A được nhận."}


def two_files(monkeypatch, **missing):
    found = {PAGE: html(PAGE, TWO), PDF: web.Fetched(PDF, "", b"%PDF-1"), SECOND: web.Fetched(SECOND, "", b"%PDF-2")}
    pages(monkeypatch, {url: page for url, page in found.items() if url not in missing.get("without", ())})
    monkeypatch.setattr(extract, "pdf_text", lambda data, tell: (READ[data], False))


def work(chosen):
    service.jobs[PAGE] = {"state": "waiting", "message": "", "title": "x"}
    service._work(PAGE, chosen)
    return store.meta(store.doc_id(PAGE)), store.passage_file(store.doc_id(PAGE))


def test_adding_reads_every_attachment_and_names_the_file_of_each_article(monkeypatch):
    two_files(monkeypatch)
    about, written = work(None)
    assert service.jobs == {} and sorted(about["files"]) == sorted([PDF, SECOND]) and about["unread"] == about["left_out"] == []
    text = written.read_text(encoding="utf-8")
    assert "15/01/2027" in text  # the page itself
    assert "— quy-dinh-hb.pdf: Điều 3. Mức học bổng" in text and "— Danh sách kèm theo: Điều 3. Danh sách" in text


def test_a_file_left_out_stays_out_and_the_others_are_ticked(monkeypatch):
    two_files(monkeypatch)
    about, _ = work([PDF])
    assert about["files"] == [PDF] and about["left_out"] == [SECOND]
    assert service.preview(PAGE)["chosen"] == [PDF]
    work([])
    assert service.preview(PAGE)["chosen"] == []


def test_a_document_added_before_all_files_were_read_offers_them_ticked(monkeypatch):
    two_files(monkeypatch)
    store.add(PAGE, "## a\n\nnội dung\n", {"title": "Cũ", "files": []})
    assert [item["old"] for item in service.state()["added"]] == [True]
    assert sorted(service.preview(PAGE)["chosen"]) == sorted([PDF, SECOND])


def test_a_document_read_again_is_no_longer_old_and_keeps_out_what_was_left_out(monkeypatch):
    two_files(monkeypatch)
    work([PDF])
    assert [item["old"] for item in service.state()["added"]] == [False]
    assert work(None)[0]["files"] == [PDF]


def test_a_bad_file_is_named_and_does_not_stop_the_others(monkeypatch):
    two_files(monkeypatch, without=[SECOND])
    about, _ = work(None)
    assert service.jobs == {} and about["files"] == [PDF]
    assert [(file["name"], file["url"]) for file in about["unread"]] == [("Danh sách kèm theo", SECOND)] and "404" in about["unread"][0]["why"]


def test_an_update_does_not_lose_a_file_the_corpus_holds(monkeypatch):
    two_files(monkeypatch)
    _, written = work(None)
    before = written.read_bytes()
    two_files(monkeypatch, without=[SECOND])
    work(None)
    assert "bản cũ" in service.jobs[PAGE]["message"] and written.read_bytes() == before


def test_a_wait_in_the_middle_goes_on_with_the_files_not_read_yet(monkeypatch):
    two_files(monkeypatch)
    answer, calls = web.fetch, []

    def fetch(url, **more):
        calls.append(url)
        if url != PAGE and calls.count(url) == 1:  # every file is refused once: more waits than one round allows
            raise web.Busy()
        return answer(url, **more)
    monkeypatch.setattr(web, "fetch", fetch)
    monkeypatch.setattr(service, "WAITS", (0,))
    service._stop.clear()
    about, _ = work(None)
    assert service.jobs == {} and len(about["files"]) == 2
    assert calls.count(PDF) == calls.count(SECOND) == 2  # none is read again after a wait


def test_stopping_forgets_only_what_has_not_started(monkeypatch):
    pages(monkeypatch, {PAGE: html(PAGE, HTML)})
    service.jobs.update({PAGE: {"state": "waiting", "message": "", "title": "x"}, PDF: {"state": "reading", "message": "", "title": "y"}})
    service.stop_waiting()
    service._work(PAGE, [])
    assert list(service.jobs) == [PDF] and store.ids() == []


def test_a_busy_site_is_waited_for_then_read(monkeypatch):
    calls = []

    def fetch(url, **_):
        calls.append(url)
        if len(calls) == 1:
            raise web.Busy()
        return html(PAGE, HTML)
    monkeypatch.setattr(web, "fetch", fetch)
    monkeypatch.setattr(service, "WAITS", (0,))
    service._stop.clear()
    service.jobs[PAGE] = {"state": "waiting", "message": "", "title": "x"}
    service._work(PAGE, [])
    assert service.jobs == {} and len(store.ids()) == 1


def test_a_site_that_stays_busy_ends_the_queue_instead_of_failing_every_document(monkeypatch):
    def fetch(url, **_):
        raise web.Busy()
    monkeypatch.setattr(web, "fetch", fetch)
    monkeypatch.setattr(service, "WAITS", (0,))
    service._stop.clear()
    service.jobs.update({PAGE: {"state": "waiting", "message": "", "title": "x"}, PDF: {"state": "waiting", "message": "", "title": "y"}})
    service._work(PAGE, [])
    assert list(service.jobs) == [PAGE] and "429" in service.jobs[PAGE]["message"]
