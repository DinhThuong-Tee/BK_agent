"""Links that moved (ctt.hust.edu.vn closed 2026-12, old http:// and www. addresses of school sites, a host typo): config/moved_links.json and the builder's rewrite."""
from __future__ import annotations

import json
import re
from pathlib import Path

from scripts.corpus_builder_v4 import MOVED_LINKS, is_hust_url, load_moved_links, moved_links

ROOT = Path(__file__).resolve().parents[2]
OLD = "https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=43"
NEW = "https://e.hust.edu.vn/students/news/quy-dinh-43-post-abc"


def test_a_link_is_replaced_only_where_it_ends():
    links = {OLD: NEW, "https://ctt.hust.edu.vn/Upload/a/files/x.doc": "https://storage.googleapis.com/hust-files/info-portal/files/x.doc"}
    text = (f"Xem {OLD}. Bài khác: {OLD}40 và {OLD}&a=1; mẫu (https://ctt.hust.edu.vn/Upload/a/files/x.doc), "
            "mẫu khác https://ctt.hust.edu.vn/Upload/a/files/x.docx")
    assert moved_links(text, links) == (
        f"Xem {NEW}. Bài khác: {OLD}40 và {OLD}&a=1; mẫu (https://storage.googleapis.com/hust-files/info-portal/files/x.doc), "
        "mẫu khác https://ctt.hust.edu.vn/Upload/a/files/x.docx")


def test_without_the_table_nothing_changes(tmp_path):
    assert load_moved_links(tmp_path / "none.json") == {}
    assert moved_links(f"Xem {OLD}", {}) == f"Xem {OLD}"


def test_the_table_maps_old_school_links_to_https_pages_of_the_school():
    table = json.loads(MOVED_LINKS.read_text(encoding="utf-8"))
    assert table["links"]
    for old, item in table["links"].items():
        new = item["new"]
        assert item["check"], old
        if old.startswith(("https://ctt.hust.edu.vn/", "http://ctt.hust.edu.vn/")):
            assert is_hust_url(new) or new.startswith("https://storage.googleapis.com/hust-files/"), new
        elif re.match(r"https?://ww\.facebook\.com/", old):   # a typo of the host, nothing else changes
            assert new == re.sub(r"^https?://ww\.", "https://www.", old), old
        else:   # an old or dead address (http://, a www. host that is gone, a club site) and its https school page
            assert re.match(r"https?://", old) and is_hust_url(new), old


def test_no_moved_source_still_names_ctt_as_its_page():
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    dead = [sid for sid, entry in registry.items()
            for field in ("source_url", "linked_from")
            if re.match(r"https?://ctt\.hust\.edu\.vn", str((entry.get("metadata") or {}).get(field) or ""))]
    assert dead == []


def test_a_storage_file_names_the_school_page_that_links_it():
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    for sid, entry in registry.items():
        metadata = entry.get("metadata") or {}
        if str(metadata.get("source_url") or "").startswith("https://storage.googleapis.com/"):
            assert is_hust_url(metadata.get("linked_from")), sid
