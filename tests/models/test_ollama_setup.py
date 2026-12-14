"""The one-click Ollama setup: the signed standalone build into data/ollama, started with the app, the model pulled.
Nothing is downloaded, installed or started here: the download, PowerShell and Ollama's API are fakes."""
from __future__ import annotations

import io
import json
import subprocess
import zipfile
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.models import router as model_router
from app.core.models import ollama as ollama_setup
from app.main import app

REAL_DISK_CHECK = ollama_setup.check_disk_space  # the fixture replaces it for the other tests


@pytest.fixture(autouse=True)
def fresh_job(monkeypatch, tmp_path):
    monkeypatch.setattr(ollama_setup, "_job", {"phase": "idle", "message": "", "percent": None, "model": None})
    monkeypatch.setattr(model_router, "OLLAMA_HOME", tmp_path / "Ollama")
    monkeypatch.setattr(model_router, "OLLAMA_MODELS", tmp_path / "Ollama" / "models")
    monkeypatch.setattr(model_router, "OLLAMA_EXE", tmp_path / "Ollama" / "ollama.exe")
    monkeypatch.setattr(ollama_setup, "_server", {})
    monkeypatch.setattr(ollama_setup.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(ollama_setup, "check_disk_space", lambda *args, **kwargs: None)


def states(*values):
    """detect_ollama answers these states in turn (the last one repeats)."""
    queue = list(values)

    def detect(refresh=False):
        value = queue.pop(0) if len(queue) > 1 else queue[0]
        return {"state": value[0], "models": value[1], "suggested_model": "qwen2.5:7b"}
    return detect


def pull_stream(lines, status=200):
    @contextmanager
    def stream(method, url, **kwargs):
        assert (method, url) == ("POST", "http://127.0.0.1:11434/api/pull")
        assert kwargs["json"] == {"model": "qwen2.5:7b", "stream": True}
        yield SimpleNamespace(status_code=status, iter_lines=lambda: iter(json.dumps(line) for line in lines))
    return stream


PULLED = [{"status": "pulling manifest"},
          {"status": "downloading", "digest": "sha256:a", "total": 4000, "completed": 1000},
          {"status": "downloading", "digest": "sha256:a", "total": 4000, "completed": 4000},
          {"status": "success"}]


def package(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def download_of(data: bytes, final_url: str = "https://release-assets.githubusercontent.com/x"):
    @contextmanager
    def download(method, url, **kwargs):
        assert (method, url) == ("GET", ollama_setup.PORTABLE_URL) and kwargs["follow_redirects"]
        yield SimpleNamespace(status_code=200, url=final_url, headers={"content-length": str(len(data))},
                              iter_bytes=lambda size: iter([data]))
    return download


def signature(status="Valid", subject="CN=Ollama Inc."):
    return lambda command, **kwargs: SimpleNamespace(returncode=0, stdout=json.dumps({"status": status, "subject": subject}))


def test_missing_ollama_is_put_in_the_app_folder_started_and_the_model_pulled(monkeypatch):
    import httpx

    data = package({"ollama.exe": b"MZ", "lib/ollama/ggml.dll": b"dll"})
    model_router.OLLAMA_MODELS.mkdir(parents=True)
    (model_router.OLLAMA_MODELS / "kept").write_bytes(b"model")

    def stream(method, url, **kwargs):
        return pull_stream(PULLED)(method, url, **kwargs) if method == "POST" else download_of(data)(method, url, **kwargs)

    monkeypatch.setattr(model_router, "detect_ollama",
                        states(("missing", []), ("not_running", []), ("not_running", []), ("no_model", []), ("ready", ["qwen2.5:7b"])))
    monkeypatch.setattr(httpx, "stream", stream)
    monkeypatch.setattr(ollama_setup.subprocess, "run", signature())
    started = []
    monkeypatch.setattr(ollama_setup.subprocess, "Popen", lambda command, **kwargs: started.append((command, kwargs)))

    ollama_setup._run("qwen2.5:7b")
    result = ollama_setup.state()
    assert result["phase"] == "done" and result["percent"] == 100, result
    home = model_router.OLLAMA_HOME
    assert (home / "ollama.exe").read_bytes() == b"MZ" and (home / "lib" / "ollama" / "ggml.dll").is_file()
    assert (home / "models" / "kept").read_bytes() == b"model", "the models are kept"
    assert [path.name for path in home.iterdir() if path.name.startswith(".install-")] == [], "the download is removed"
    command, kwargs = started[0]
    assert command == [str(home / "ollama.exe"), "serve"]
    assert kwargs["env"]["OLLAMA_MODELS"] == str(model_router.OLLAMA_MODELS)
    assert kwargs["env"]["USERPROFILE"] == kwargs["env"]["HOME"] == str(home), "its ~/.ollama is data/ollama/.ollama"


@pytest.mark.parametrize("files, status, words", [
    ({"ollama.exe": b"MZ"}, "HashMismatch", "chữ ký"),
    ({"../evil.exe": b"MZ", "ollama.exe": b"MZ"}, "Valid", "đường dẫn lạ"),
    ({"readme.txt": b"x"}, "Valid", "không có ollama.exe"),
])
def test_only_a_signed_package_is_moved_in(monkeypatch, files, status, words):
    import httpx

    monkeypatch.setattr(model_router, "detect_ollama", states(("missing", [])))
    monkeypatch.setattr(httpx, "stream", download_of(package(files)))
    monkeypatch.setattr(ollama_setup.subprocess, "run", signature(status))
    monkeypatch.setattr(ollama_setup.subprocess, "Popen", lambda *a, **k: pytest.fail("nothing runs"))
    ollama_setup._run("qwen2.5:7b")
    assert ollama_setup.state()["phase"] == "failed" and words in ollama_setup.state()["message"]
    assert not model_router.OLLAMA_EXE.exists()
    assert not (model_router.OLLAMA_HOME.parent / "evil.exe").exists()


def test_a_download_from_another_host_is_not_used(monkeypatch):
    import httpx

    monkeypatch.setattr(model_router, "detect_ollama", states(("missing", [])))
    monkeypatch.setattr(httpx, "stream", download_of(package({"ollama.exe": b"MZ"}), "https://example.com/x.zip"))
    ollama_setup._run("qwen2.5:7b")
    assert ollama_setup.state()["phase"] == "failed" and not model_router.OLLAMA_EXE.exists()


def test_signature_must_be_valid_and_name_ollama(monkeypatch, tmp_path):
    def answer(status, subject):
        return lambda command, **kwargs: SimpleNamespace(returncode=0, stdout=json.dumps({"status": status, "subject": subject}))

    monkeypatch.setattr(ollama_setup.subprocess, "run", answer("Valid", "CN=Ollama Inc., O=Ollama Inc."))
    ollama_setup.verify_signature(tmp_path / "x.exe")
    monkeypatch.setattr(ollama_setup.subprocess, "run", answer("Valid", "CN=Someone Else"))
    with pytest.raises(ollama_setup.SetupFailed):
        ollama_setup.verify_signature(tmp_path / "x.exe")


def test_a_running_ollama_only_pulls_and_a_pull_error_is_shown(monkeypatch):
    import httpx

    monkeypatch.setattr(model_router, "detect_ollama", states(("no_model", [])))
    monkeypatch.setattr(httpx, "stream", pull_stream([{"status": "pulling manifest"}, {"error": "file does not exist"}]))
    monkeypatch.setattr(ollama_setup.subprocess, "Popen", lambda *a, **k: pytest.fail("must not start Ollama again"))
    ollama_setup._run("qwen2.5:7b")
    assert ollama_setup.state()["phase"] == "failed" and "file does not exist" in ollama_setup.state()["message"]


def test_disk_space_is_checked_before_the_pull(monkeypatch, tmp_path):
    monkeypatch.setattr(ollama_setup.shutil, "disk_usage", lambda path: SimpleNamespace(free=2 * 1024**3))
    with pytest.raises(ollama_setup.SetupFailed, match="2.0 GB"):
        REAL_DISK_CHECK(tmp_path)


def test_start_checks_the_model_name_and_one_job_at_a_time(monkeypatch):
    monkeypatch.setattr(ollama_setup, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(ollama_setup.threading, "Thread", lambda **kwargs: SimpleNamespace(start=lambda: None))
    with pytest.raises(ollama_setup.SetupFailed, match="không hợp lệ"):
        ollama_setup.start("qwen; rm -rf /")
    assert ollama_setup.start("qwen2.5:7b")["phase"] == "starting"
    with pytest.raises(ollama_setup.SetupFailed, match="Đang cài đặt"):
        ollama_setup.start("qwen2.5:7b")


def test_setup_routes_only_from_the_app():
    with TestClient(app) as http:
        assert http.get("/v1/models/ollama/setup").json()["phase"] == "idle"
        assert http.post("/v1/models/ollama/setup", json={}, headers={"Origin": "https://evil.example"}).status_code == 403


def stalled_then(lines_by_model):
    """Each pulled model either hangs (None: the read times out) or answers its lines."""
    import httpx

    pulled = []

    @contextmanager
    def stream(method, url, **kwargs):
        model = kwargs["json"]["model"]
        pulled.append(model)
        lines = lines_by_model[model]

        def iter_lines():
            if lines is None:
                raise httpx.ReadTimeout("no byte for 90 s")
            return iter(json.dumps(line) for line in lines)
        yield SimpleNamespace(status_code=200, iter_lines=iter_lines)
    return stream, pulled


def test_a_stuck_pull_moves_to_the_same_model_on_hugging_face(monkeypatch):
    import httpx

    mirror = ollama_setup.MIRRORS["qwen2.5:7b"]
    stream, pulled = stalled_then({"qwen2.5:7b": None, mirror: PULLED})
    monkeypatch.setattr(httpx, "stream", stream)
    monkeypatch.setattr(model_router, "detect_ollama", states(("no_model", [])))
    saved = []
    monkeypatch.setattr(ollama_setup, "use_model", saved.append)
    ollama_setup._run("qwen2.5:7b")
    assert pulled == ["qwen2.5:7b", mirror]
    assert ollama_setup.state()["phase"] == "done" and mirror in ollama_setup.state()["message"]
    assert saved == [mirror]  # the local source now answers with the model that was actually pulled


def test_a_stuck_pull_without_a_mirror_says_the_network_blocks_it(monkeypatch):
    import httpx

    stream, _ = stalled_then({"llama3:8b": None})
    monkeypatch.setattr(httpx, "stream", stream)
    monkeypatch.setattr(model_router, "detect_ollama", states(("no_model", [])))
    ollama_setup._run("llama3:8b")
    assert ollama_setup.state()["phase"] == "failed" and "VPN" in ollama_setup.state()["message"]


def test_no_progress_while_ollama_keeps_retrying_counts_as_stuck(monkeypatch):
    import httpx

    clock = iter([0, 10, 50, 100, 200])
    endless = [{"status": "pulling 2bada8a74506", "digest": "sha256:a", "total": 4000, "completed": 0}] * 10
    monkeypatch.setattr(httpx, "stream", pull_stream(endless))
    with pytest.raises(ollama_setup.Stalled):
        ollama_setup.pull("qwen2.5:7b", stall_seconds=90, clock=lambda: next(clock))


def test_an_already_pulled_mirror_is_used_without_pulling(monkeypatch):
    mirror = ollama_setup.MIRRORS["qwen2.5:7b"]
    monkeypatch.setattr(model_router, "detect_ollama", states(("ready", [mirror])))
    import httpx
    monkeypatch.setattr(httpx, "stream", lambda *a, **k: pytest.fail("nothing to pull"))
    saved = []
    monkeypatch.setattr(ollama_setup, "use_model", saved.append)
    ollama_setup._run("qwen2.5:7b")
    assert saved == [mirror] and ollama_setup.state()["phase"] == "done"


def test_model_names_from_hugging_face_are_accepted_but_not_paths(monkeypatch):
    monkeypatch.setattr(ollama_setup, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(ollama_setup.threading, "Thread", lambda **kwargs: SimpleNamespace(start=lambda: None))
    with pytest.raises(ollama_setup.SetupFailed, match="không hợp lệ"):
        ollama_setup.start("hf.co/../evil")
    assert ollama_setup.start("hf.co/bartowski/Qwen2.5-7B-Instruct-GGUF:Q4_K_M")["phase"] == "starting"


def test_ollama_is_started_as_a_server_without_its_window(monkeypatch, tmp_path):
    exe = tmp_path / "Ollama" / "ollama.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"")
    (exe.parent / "ollama app.exe").write_bytes(b"")  # the app with a window, installed next to it
    monkeypatch.setattr(model_router, "OLLAMA_EXE", exe)
    started = []
    monkeypatch.setattr(ollama_setup.subprocess, "Popen", lambda command, **kwargs: started.append((command, kwargs)))
    ollama_setup.launch()
    command, kwargs = started[0]
    assert command == [str(exe), "serve"]
    assert kwargs["creationflags"] & ollama_setup.NO_WINDOW == ollama_setup.NO_WINDOW


def test_ollama_starts_with_the_app_when_it_is_in_the_app_folder(monkeypatch):
    model_router.OLLAMA_EXE.parent.mkdir(parents=True)
    model_router.OLLAMA_EXE.write_bytes(b"MZ")
    monkeypatch.setattr(model_router, "active", lambda: True)
    monkeypatch.setattr(model_router, "ollama_state", lambda refresh=False: {"state": "not_running", "models": []})
    monkeypatch.setattr(model_router, "detect_ollama", lambda refresh=False: {"state": "ready", "models": []})
    monkeypatch.setattr(model_router, "load_settings", lambda: {"default": "some-cloud-model"})
    monkeypatch.setattr(ollama_setup.sys, "platform", "win32")
    started = []
    monkeypatch.setattr(ollama_setup.subprocess, "Popen", lambda command, **kwargs: started.append(command))
    ollama_setup.on_startup()
    assert started == [[str(model_router.OLLAMA_EXE), "serve"]]


def test_nothing_starts_without_the_app_copy(monkeypatch):
    monkeypatch.setattr(model_router, "active", lambda: True)
    monkeypatch.setattr(ollama_setup.sys, "platform", "win32")
    monkeypatch.setattr(ollama_setup.shutil, "which", lambda name: "C:/Program Files/Ollama/ollama.exe")
    monkeypatch.setattr(ollama_setup.subprocess, "Popen", lambda *a, **k: pytest.fail("an Ollama of Windows never starts"))
    ollama_setup.on_startup()


def test_the_app_stops_the_ollama_it_started():
    class Process:
        stopped = False
        def poll(self): return None if not self.stopped else 0
        def terminate(self): self.stopped = True
        def wait(self, timeout=None): return 0
    process = Process()
    ollama_setup._server["process"] = process
    ollama_setup.stop()
    assert process.stopped and ollama_setup._server == {}
