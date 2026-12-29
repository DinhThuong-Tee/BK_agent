"""The search model's download (app/skill_runtime/student_qa/search_model.py) against a small server on this machine that cuts
the line, is away for a while, or answers with a Wi-Fi sign-in page. The two "files" are a few hundred kilobytes."""
import hashlib
import os
import time
from collections import namedtuple
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import download
from app.main import app
from app.skill_runtime.student_qa import runtime_service, search_model
from app.skill_runtime.student_qa.regulations.embedding_model import LocalE5Embedding
from app.skill_runtime.student_qa.regulations.hybrid_retrieval import HybridRegulationRetriever
from tests.file_host import Host

LOCAL = {"Origin": "http://127.0.0.1:8000"}
CONTENT = {"tokenizer.json": os.urandom(40_000), "model.onnx": os.urandom(900_000)}


@pytest.fixture
def host(tmp_path, monkeypatch):
    server = Host(CONTENT)
    monkeypatch.setattr(search_model, "SOURCE", server.url("onnx"))
    monkeypatch.setattr(search_model, "FILES", {name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in CONTENT.items()})
    monkeypatch.setattr(download, "WAITS", (0.05, 0.1))
    monkeypatch.setattr(search_model, "_folder", lambda: tmp_path / "onnx")
    monkeypatch.setattr(search_model, "_job", {"thread": None, "phase": None, "message": ""})
    server.reloads = []
    monkeypatch.setattr(runtime_service, "service", type("Service", (), {"retriever": type("Retriever", (), {
        "reload": staticmethod(lambda: server.reloads.append(1) or True)})()})())
    yield server
    server.gate.set()
    search_model.pause()
    server.close()


def wait_for(phase, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = search_model.state()
        if found.phase == phase:
            return found
        time.sleep(0.01)
    raise AssertionError(f"still {search_model.state()}")


def files(tmp_path):
    return {path.name: path.read_bytes() for path in (tmp_path / "onnx").iterdir()}


def test_both_files_arrive_checked_and_the_search_uses_them_at_once(host, tmp_path):
    assert search_model.state().phase == "missing"
    search_model.start()
    assert wait_for("ready").done_mb == search_model.state().total_mb
    assert files(tmp_path) == CONTENT  # no .part, no marker left
    assert host.reloads == [1]


def test_a_cut_line_goes_on_from_where_it_stopped(host, tmp_path):
    host.cuts = [40_000, 300_000, 250_000]  # the tokenizer whole, the model cut twice
    search_model.start()
    wait_for("ready")
    assert files(tmp_path) == CONTENT
    asked = [start for name, start in host.asked if name == "model.onnx"]
    assert len(asked) == 3 and asked[0] is None
    assert [int(start.removeprefix("bytes=").rstrip("-")) for start in asked[1:]] == [300_000, 550_000]


def test_without_a_network_it_says_so_and_goes_on_when_it_is_back(host, tmp_path):
    host.away = True
    search_model.start()
    assert "Có mạng lại là app tự tải tiếp" in wait_for("waiting").message
    host.away = False
    wait_for("ready")
    assert files(tmp_path) == CONTENT


@pytest.mark.parametrize("answer", [(200, b"<html>Wi-Fi sign in</html>"), (503, b""), (429, b"")])
def test_an_answer_that_is_not_the_file_is_not_kept(host, tmp_path, answer):
    host.instead = [answer] * 2
    search_model.start()
    wait_for("ready")
    assert files(tmp_path) == CONTENT


def test_a_file_with_other_bytes_is_never_put_in_place(host, tmp_path):
    host.content["model.onnx"] = os.urandom(900_000)
    search_model.start()
    assert "sai nội dung" in wait_for("failed").message
    assert "model.onnx" not in files(tmp_path) and host.reloads == []


def test_a_file_gone_from_the_source_is_not_asked_for_again(host):
    host.instead = [(404, b"")]
    search_model.start()
    assert "không còn tệp này" in wait_for("failed").message
    assert len(host.asked) == 1


def test_a_full_disk_is_told_before_anything_is_fetched(host, monkeypatch):
    monkeypatch.setattr(download.shutil, "disk_usage", lambda path: namedtuple("usage", "total used free")(10**9, 10**9, 50_000_000))
    search_model.start()
    assert "Ổ đĩa chỉ còn 50 MB" in wait_for("failed").message
    assert host.asked == []


def test_paused_it_keeps_what_arrived_and_does_not_go_on_by_itself(host, tmp_path, monkeypatch):
    host.cuts = [40_000, 300_000]
    monkeypatch.setattr(download, "WAITS", (30,))
    search_model.start()
    wait_for("waiting")
    assert search_model.pause().phase == "missing"
    assert len(files(tmp_path)["model.onnx.part"]) == 300_000
    search_model.on_startup()  # the app opens again: the student had paused
    assert search_model.state().phase == "missing"
    search_model.start()  # «Tải tiếp»
    wait_for("ready")
    assert host.asked[-1] == ("model.onnx", "bytes=300000-")


def test_closed_in_the_middle_it_goes_on_when_the_app_opens(host, tmp_path):
    folder = tmp_path / "onnx"
    folder.mkdir()
    (folder / "tokenizer.json").write_bytes(CONTENT["tokenizer.json"])
    (folder / "model.onnx.part").write_bytes(CONTENT["model.onnx"][:500_000])
    search_model.on_startup()
    assert search_model.state().phase == "missing"  # nobody asked for it
    (folder / search_model.WANTED).touch()
    search_model.on_startup()
    wait_for("ready")
    assert host.asked == [("model.onnx", "bytes=500000-")]
    assert files(tmp_path) == CONTENT


def test_pressed_twice_it_downloads_once(host):
    host.gate.clear()
    client = TestClient(app)
    first = client.post("/v1/search-model/download", json={}, headers=LOCAL).json()
    second = client.post("/v1/search-model/download", json={}, headers=LOCAL).json()
    assert (first["phase"], second["phase"]) == ("downloading", "downloading")
    host.gate.set()
    wait_for("ready")
    assert [name for name, _ in host.asked] == ["tokenizer.json", "model.onnx"]
    assert client.get("/v1/search-model").json()["phase"] == "ready"
    assert client.get("/health").json()["search_model"] is True


def test_another_site_cannot_start_it(host):
    client = TestClient(app)
    for path in ("/v1/search-model/download", "/v1/search-model/pause"):
        assert client.post(path, json={}, headers={"Origin": "http://evil.example"}).status_code == 403
    assert host.asked == []


def test_a_downloaded_model_that_will_not_open_is_told_and_opened_again_when_pressed(host, monkeypatch):
    opens = [False, True]
    monkeypatch.setattr(runtime_service.service.retriever.__class__, "reload", staticmethod(lambda: opens.pop(0)))
    search_model.start()
    assert "chưa mở được" in wait_for("failed").message
    search_model.start()  # «Thử lại»: both files are there, nothing to fetch
    wait_for("ready")
    assert opens == [] and len(host.asked) == 2


def test_a_folder_that_cannot_be_written_is_told(host, tmp_path):
    (tmp_path / "onnx").write_text("not a folder")
    assert "Không ghi được" in search_model.start().message
    assert host.asked == []


def test_reload_does_not_wait_out_an_earlier_failure(tmp_path):
    """Without the model the first question failed to load it; the retry waited 5 and 10 minutes."""
    loads = []

    class Late(LocalE5Embedding):
        def _load(self):
            if self._failed_at is not None:
                raise RuntimeError("not retried yet")
            loads.append(1)

    late = Late(tmp_path)
    hybrid = HybridRegulationRetriever(object(), tmp_path / "index.npz", enabled=True, embedder=late)
    hybrid._index = object()
    hybrid._failed_at = late._failed_at = time.monotonic()
    assert hybrid.warm() is False
    assert hybrid.reload() is True and loads == [1]


def test_a_model_that_was_never_downloaded_is_no_error_in_the_log(tmp_path, caplog):
    hybrid = HybridRegulationRetriever(object(), tmp_path / "index.npz", enabled=True, embedder=LocalE5Embedding(tmp_path))
    hybrid._index = object()
    with caplog.at_level("INFO"):
        assert hybrid.warm() is False
    (tmp_path / "model.onnx").write_bytes(b"broken")
    hybrid._failed_at, hybrid._embedder = None, LocalE5Embedding(tmp_path)
    with caplog.at_level("INFO"):
        assert hybrid.warm() is False
    assert [record.levelname for record in caplog.records if "embedding_hybrid_unavailable" in record.message] == ["INFO", "ERROR"]


def test_the_pinned_files_are_the_ones_on_this_computer():
    """The hashes in the code, against the real files when the developer has them."""
    folder = search_model.settings.embedding_model_dir
    if not search_model._in_place():
        pytest.skip("Local E5 model is optional")
    name = "tokenizer.json"
    assert hashlib.sha256(Path(folder / name).read_bytes()).hexdigest() == search_model.FILES[name][1]
