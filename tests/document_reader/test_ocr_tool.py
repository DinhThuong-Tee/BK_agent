"""«Tải công cụ đọc ảnh» (app/skill_runtime/document_reader/ocr_tool.py) and the package it fetches
(scripts/release/ocr_tool.py). No network: the download is a stand-in."""
from __future__ import annotations

import io
import json
import re
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.skill_runtime.document_reader import ocr_tool
from mcp_servers.services.document_reader import ocr

SOURCE = ocr.PROGRAM / ".tools" / "Tesseract"


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(ocr, "TOOL_FOLDER", tmp_path / "tools" / "Tesseract")
    monkeypatch.setattr(ocr_tool, "_job", {"thread": None, "phase": None, "message": ""})
    ocr.languages.cache_clear()
    yield tmp_path / "tools"
    ocr.languages.cache_clear()


def fake_download(monkeypatch):
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as package:
        package.writestr("tesseract.exe", b"x")
        package.writestr("tessdata/vie.traineddata", b"x")
    monkeypatch.setattr(ocr_tool.downloads, "fetch", lambda remote, target, stop, tell: target.write_bytes(packed.getvalue()))


def test_the_download_is_unpacked_where_ocr_looks_for_it(monkeypatch, folder):
    fake_download(monkeypatch)
    monkeypatch.delenv("TESSERACT_CMD", raising=False)
    monkeypatch.setattr(ocr, "languages", type("L", (), {"__call__": lambda self, exe: "vie+eng" if str(folder) in exe else "eng",
                                                         "cache_clear": lambda self: None})())
    assert ocr_tool.state().phase == "missing"
    ocr_tool.start()
    ocr_tool._job["thread"].join(timeout=30)
    assert ocr_tool.state().phase == "ready"
    assert ocr._tesseract() == str(folder / "Tesseract" / "tesseract.exe")
    assert not (folder / ocr_tool.NAME).exists() and not (folder / ocr_tool.WANTED).exists()


def test_it_is_started_only_by_a_click_of_the_page(monkeypatch):
    monkeypatch.setattr(ocr_tool, "start", lambda: pytest.fail("started without a click"))
    assert TestClient(app).post("/v1/ocr-tool/download", json={}).status_code == 403


def test_a_copy_with_its_own_data_is_started_from_its_folder(tmp_path, monkeypatch):
    """Tesseract cannot open a path with Vietnamese letters."""
    monkeypatch.delenv("TESSDATA_PREFIX", raising=False)
    folder = tmp_path / "Người dùng"
    (folder / "tessdata").mkdir(parents=True)
    near = ocr._near(str(folder / "tesseract.exe"))
    assert near["cwd"] == str(folder) and near["env"]["TESSDATA_PREFIX"] == "tessdata"
    assert ocr._near("tesseract") == {}


@pytest.mark.skipif(not (SOURCE / "tesseract.exe").is_file(), reason="no .tools/Tesseract on this machine")
def test_the_pinned_package_is_the_one_the_script_builds(tmp_path):
    from scripts.release import ocr_tool as packing

    size, digest = packing.build(target=tmp_path / ocr_tool.NAME)
    assert (packing.NAME, size, digest) == (ocr_tool.NAME, ocr_tool.REMOTE.size, ocr_tool.REMOTE.sha256)


def test_every_packed_library_has_its_licence_and_source():
    """The package is passed on under the GPL: each licence text it names is there, and each source archive is pinned."""
    from scripts.release import ocr_sources, ocr_tool as packing

    notice = (packing.LICENCES / "THIRD-PARTY.txt").read_text(encoding="utf-8")
    texts = {path.name for path in packing.LICENCES.iterdir()}
    named = set(re.findall(r"[\w.-]+-(?:LICENSE|COPYING|README|notice)[\w.-]*?\.(?:txt|md)", notice))
    assert named and named <= texts
    pinned = json.loads(ocr_sources.MANIFEST.read_text(encoding="utf-8"))
    assert len(pinned) == 28 and all(entry["url"].startswith("https://") and len(entry["sha256"]) == 64 for entry in pinned)
    if (SOURCE / "tesseract.exe").is_file():
        assert all(path.name in notice for path in packing.needed(SOURCE) if path.suffix in (".dll", ".exe"))
