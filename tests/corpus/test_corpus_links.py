"""Links on official pages reach the index as "text (https://…)" (scripts/_html_links.py, rebuild_input.clean_body)."""
from bs4 import BeautifulSoup

from scripts._html_links import inline_links
from scripts.rebuild_input import clean_body


def text(html, base=None):
    soup = BeautifulSoup(html, "html.parser")
    inline_links(soup, base)
    return soup.get_text("")


def test_link_text_gets_its_address():
    assert text('Tham khảo mẫu đơn <a href="https://ctt-sis.hust.edu.vn/Don.doc">tại đây</a>') == \
        "Tham khảo mẫu đơn tại đây (https://ctt-sis.hust.edu.vn/Don.doc)"


def test_relative_link_resolved_and_space_kept():
    assert text('Tải giấy <a href="/files/a.doc">tại đây </a>và in ra', "https://ctt.hust.edu.vn/x") == \
        "Tải giấy tại đây (https://ctt.hust.edu.vn/files/a.doc) và in ra"


def test_neighbouring_links_to_one_address_show_it_once():
    html = ('<a href="https://a.hust.edu.vn/f.docx">(</a><a href="https://a.hust.edu.vn/f.docx">Biểu mẫu xem tại đây</a>'
            '<a href="https://a.hust.edu.vn/f.docx">)</a>')
    assert text(html) == "(Biểu mẫu xem tại đây) (https://a.hust.edu.vn/f.docx)"
    assert text('<a href="https://x.hust.edu.vn/g">tại đây</a> <a href="https://x.hust.edu.vn/g">(click)</a>') == \
        "tại đây (click) (https://x.hust.edu.vn/g)"


def test_address_text_and_non_web_links_unchanged():
    assert text('<a href="https://nhaphoc.hust.edu.vn">https://nhaphoc.hust.edu.vn;</a>') == "https://nhaphoc.hust.edu.vn;"
    assert text('<a href="http://www.ctsv.hust.edu.vn">www.ctsv.hust.edu.vn</a>') == "www.ctsv.hust.edu.vn"
    assert text('<a href="mailto:a@hust.edu.vn">a@hust.edu.vn</a> <a href="#top">lên đầu</a>') == "a@hust.edu.vn lên đầu"


def test_official_sources_keep_links_archive_notes_do_not():
    body = "Mẫu đơn tại đây (https://ctt.hust.edu.vn/a.doc); xem [sổ tay](https://ctsv.hust.edu.vn/69)."
    assert clean_body(body, keep_links=True) == \
        "Mẫu đơn tại đây (https://ctt.hust.edu.vn/a.doc); xem sổ tay (https://ctsv.hust.edu.vn/69)."
    assert "https://" not in clean_body(body)


def test_link_with_spaces_is_encoded():
    assert text('<a href="https://ctt.hust.edu.vn/Upload/Nguyen Quoc Dat/a b.docx">tại đây</a>') == \
        "tại đây (https://ctt.hust.edu.vn/Upload/Nguyen%20Quoc%20Dat/a%20b.docx)"


def test_citation_label_uses_registry_title_and_official_url(tmp_path):
    import json
    from app.skill_runtime.student_qa.regulations.source_labels import label
    registry = tmp_path / "registry.json"
    registry.write_text(json.dumps({"qd5445-2025": {
        "verification": "DA_DOI_CHIEU",
        "metadata": {"title": "Quy chế đào tạo 2025", "decision_number": "5445/QĐ-ĐHBK",
                     "source_url": "https://ctt.hust.edu.vn/qc.pdf"}}}), encoding="utf-8")
    official = label("kb_04_phuc_khao__qd5445-2025_01.md", "", registry)
    assert (official.title, official.url, official.verified) == \
        ("Quy chế đào tạo 2025 (QĐ 5445/QĐ-ĐHBK)", "https://ctt.hust.edu.vn/qc.pdf", True)
    hundredth = label("kb_04_phuc_khao__qd5445-2025_100.md", "", registry)  # the builder numbers past 99
    assert (hundredth.source_id, hundredth.url, hundredth.verified) == \
        ("qd5445-2025", "https://ctt.hust.edu.vn/qc.pdf", True)
    note = label("kb_04_phuc_khao__thamkhao_01.md", "> Nguồn: S014; THAM_KHAO.", registry)
    assert (note.source_id, note.title, note.url, note.verified) == ("S014", "Tài liệu tổng hợp tham khảo", None, False)
    unknown = label("other.md", "", registry)
    assert unknown.title == "other.md" and unknown.url is None
