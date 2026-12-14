"""Ollama on this computer, the built-in default model (owner, 2026-11-30; docs/model_settings.md): install it, start
it and pull its model, so a student without any key gets a local AI without a browser or a terminal.

Each run is one job in the background, started only when the student presses «Tải về Ollama» in Cài đặt model (POST
with the local-JSON guard; chủ dự án, 2026-12-09: never by itself); the page shows its progress and «Thử lại» after a
failure. ``on_startup`` only starts an Ollama that is already in data/ollama: it never downloads or pulls anything.
Ollama is part of the app (chủ dự án, 2026-12-09): the standalone build (``ollama.exe`` and ``lib/``, no window, no
tray icon, nothing installed for Windows) lives in data/ollama and its models in data/ollama/models
(``model_router.OLLAMA_HOME`` / ``OLLAMA_MODELS``). When the app opens it starts ``ollama serve`` with no window, if
that copy is there; the process is in a Windows job that ends with the app's process (``_tie_to_app``), and the app
also stops it on shutdown (``stop``). An Ollama installed for Windows is never looked for or started.

Safety:
- the standalone zip comes from the fixed https://ollama.com address (redirected to Ollama's GitHub release); it is
  unpacked in a folder of its own (no path may leave it), and ``ollama.exe`` must carry a valid Authenticode signature
  naming Ollama before anything is moved into place or run;
- the model name must match a plain pattern; it is pulled through Ollama's own API on 127.0.0.1;
- free disk space is checked before the download and before the pull.

The image reader (task ``ocr``) can also be a model on this Ollama (``ollama-ocr``). It counts as there only while
Ollama runs and has pulled it (``usable``).
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from app.core.models import router as model_router

logger = logging.getLogger(__name__)
PORTABLE_URL = "https://ollama.com/download/ollama-windows-amd64.zip"
# Where that address leads (2026-12-09): ollama.com → github.com release → GitHub's file host.
DOWNLOAD_HOSTS = {"ollama.com", "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
NEEDED_INSTALL_BYTES = 6 * 1024**3  # the zip is about 1.7 GB and unpacks to about 3.5 GB
MODEL_NAME = re.compile(r"^(?:[a-z0-9][a-z0-9._-]{0,60}(?::[a-z0-9._-]{1,40})?"
                        r"|hf\.co/[A-Za-z0-9._-]{1,60}/[A-Za-z0-9._-]{1,80}(?::[A-Za-z0-9._-]{1,40})?)$")
# Ollama's own model files are served from Cloudflare R2 (*.r2.cloudflarestorage.com), which some networks cannot
# reach (seen 2026-11-27: every connection timed out while ollama.com and Hugging Face worked). The same model as a
# single GGUF file on Hugging Face, which Ollama pulls itself ("hf.co/<user>/<repo>:<quant>").
MIRRORS = {"qwen2.5:7b": "hf.co/bartowski/Qwen2.5-7B-Instruct-GGUF:Q4_K_M"}
STALL_SECONDS = 90  # no new byte for this long: the pull is stuck (Ollama retries silently for ever)
NETWORK_BLOCKED = ("Không tải được model: mạng của bạn không kết nối được máy chủ tải của Ollama. Thử bật VPN hoặc "
                   "ứng dụng 1.1.1.1 (WARP) rồi bấm lại; phần đã tải được giữ lại.")
NEEDED_FREE_BYTES = 8 * 1024**3  # a 7B model is about 4.7 GB; keep room for the unpacking
START_WAIT_SECONDS = 60
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_lock = threading.Lock()
_server: dict = {}  # the Ollama the app started: "process", and "job" (the Windows job handle)
_job: dict = {"phase": "idle", "message": "", "percent": None, "model": None}


class SetupFailed(RuntimeError):
    """A Vietnamese message for the page."""


class Stalled(SetupFailed):
    """The pull made no progress for STALL_SECONDS."""


def state() -> dict:
    with _lock:
        return dict(_job)


def _set(**changes) -> None:
    with _lock:
        _job.update(changes)


def running() -> bool:
    return state()["phase"] in {"installing", "starting", "pulling"}


def start(model: str | None = None) -> dict:
    """Start the job (install if missing, start if stopped, pull the model); returns its first state."""
    if sys.platform != "win32":
        raise SetupFailed("Cài tự động chỉ hỗ trợ Windows. Hãy cài Ollama từ ollama.com.")
    model = (model or model_router.OLLAMA_MODEL).strip()
    if not MODEL_NAME.match(model) or ".." in model:
        raise SetupFailed("Tên model không hợp lệ.")
    with _lock:
        if _job["phase"] in {"installing", "starting", "pulling"}:
            raise SetupFailed("Đang cài đặt, chờ xong rồi thử lại.")
        _job.update(phase="starting", message="Đang kiểm tra Ollama…", percent=None, model=model)
    threading.Thread(target=_run, args=(model,), name="ollama-setup", daemon=True).start()
    return state()


def _run(model: str) -> None:
    try:
        found = model_router.detect_ollama(refresh=True)
        if found["state"] == "missing":
            _set(phase="installing", message="Đang tải và cài Ollama (chỉ cho tài khoản Windows này)…")
            install()
            found = model_router.detect_ollama(refresh=True)
        if found["state"] in {"missing", "not_running"}:
            _set(phase="starting", message="Đang mở Ollama…")
            launch()
            found = wait_until_running()
        if model not in found.get("models", []) and MIRRORS.get(model) not in found.get("models", []):
            check_disk_space()
            _set(phase="pulling", message=f"Đang kết nối để tải model {model}…", percent=None)
            try:
                pull(model)
            except Stalled:
                mirror = MIRRORS.get(model)
                if not mirror:
                    raise SetupFailed(NETWORK_BLOCKED) from None
                logger.warning("Ollama pull of %s made no progress; trying %s", model, mirror)
                _set(message="Máy chủ tải của Ollama không phản hồi; đang tải cùng model từ Hugging Face…", percent=None)
                pull(mirror)
                model = mirror
        elif MIRRORS.get(model) in found.get("models", []):
            model = MIRRORS[model]
        use_model(model)
        model_router.detect_ollama(refresh=True)
        _set(phase="done", message=f"Xong. Ollama đã chạy với model {model}; BK-Agent dùng được ngay.", percent=100)
    except SetupFailed as error:
        _set(phase="failed", message=str(error))
    except Exception:  # noqa: BLE001 - logged; the page gets a plain message
        logger.exception("Ollama setup failed")
        _set(phase="failed", message="Cài đặt chưa xong do lỗi không mong muốn. Xem logs/app.log, rồi thử lại.")


# --- steps ---------------------------------------------------------------------------------------------------------

def install() -> None:
    """The standalone build into data/ollama (``model_router.OLLAMA_HOME``); nothing is installed for Windows.

    Downloaded over https from ``PORTABLE_URL`` (hosts in ``DOWNLOAD_HOSTS`` only), unpacked into a folder of its own
    next to the target, ``ollama.exe`` checked (``verify_signature``), and only then moved in; ``models/`` is kept."""
    import zipfile
    from urllib.parse import urlsplit

    import httpx

    home = model_router.OLLAMA_HOME
    home.mkdir(parents=True, exist_ok=True)
    check_disk_space(home, NEEDED_INSTALL_BYTES, "cài Ollama")
    work = Path(tempfile.mkdtemp(prefix=".install-", dir=home))
    archive, unpacked = work / "ollama-windows-amd64.zip", work / "files"
    try:
        with httpx.stream("GET", PORTABLE_URL, follow_redirects=True, timeout=60) as response:
            where = urlsplit(str(response.url))
            if response.status_code != 200 or where.scheme != "https" or where.hostname not in DOWNLOAD_HOSTS:
                raise SetupFailed("Không tải được Ollama.")
            total = int(response.headers.get("content-length") or 0)
            done = 0
            with archive.open("wb") as output:
                for chunk in response.iter_bytes(1 << 20):
                    output.write(chunk)
                    done += len(chunk)
                    if total:
                        _set(percent=round(done * 100 / total))
        _set(message="Đang giải nén Ollama…", percent=None)
        try:
            with zipfile.ZipFile(archive) as package:
                root = unpacked.resolve()
                for member in package.infolist():
                    if not (unpacked / member.filename).resolve().is_relative_to(root):
                        raise SetupFailed("Gói Ollama tải về có đường dẫn lạ nên không được dùng.")
                package.extractall(unpacked)
        except zipfile.BadZipFile:
            raise SetupFailed("Gói Ollama tải về bị hỏng; thử lại.") from None
        if not (unpacked / "ollama.exe").is_file():
            raise SetupFailed("Gói Ollama tải về không có ollama.exe.")
        verify_signature(unpacked / "ollama.exe")
        for item in unpacked.iterdir():
            target = home / item.name
            if item.name == "models":
                continue
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()
            item.replace(target)  # the same folder tree: a rename, not a copy
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if not model_router.OLLAMA_EXE.is_file():
        raise SetupFailed("Chưa cài được Ollama. Có thể mạng chặn tải về; thử lại.")


def verify_signature(path: Path) -> None:
    """Run nothing that is not signed by Ollama (Windows Authenticode, checked by PowerShell)."""
    # The path goes through the environment: with -Command, extra arguments are joined into the command text.
    script = ("$s = Get-AuthenticodeSignature -LiteralPath $env:BK_AGENT_SIGNED_FILE; "
              "[Console]::Out.Write((@{status=[string]$s.Status; subject=[string]$s.SignerCertificate.Subject} | ConvertTo-Json -Compress))")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                            capture_output=True, text=True, timeout=60, creationflags=NO_WINDOW,
                            env={**os.environ, "BK_AGENT_SIGNED_FILE": str(path)})
    try:
        found = json.loads(result.stdout or "{}")
    except ValueError:
        found = {}
    if found.get("status") != "Valid" or "ollama" not in str(found.get("subject", "")).lower():
        raise SetupFailed("Bộ cài tải về không có chữ ký hợp lệ của Ollama nên không được chạy.")


def launch() -> None:
    """``ollama serve`` from data/ollama, with no window, tied to the app (``_tie_to_app``)."""
    if not model_router.OLLAMA_EXE.is_file():
        raise SetupFailed("Chưa có Ollama trong thư mục của app.")
    model_router.OLLAMA_MODELS.mkdir(parents=True, exist_ok=True)
    try:
        process = subprocess.Popen([str(model_router.OLLAMA_EXE), "serve"], creationflags=NO_WINDOW,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   close_fds=True, env=launch_env())
    except OSError:
        raise SetupFailed("Không mở được Ollama.") from None
    _server["process"] = process
    _tie_to_app(process)


def _tie_to_app(process) -> None:
    """Put Ollama in a Windows job that kills it, and the model runners it starts, when the job handle closes: when
    the app stops, and also when its process is killed. A failure is only logged (``stop`` still ends it)."""
    handle = getattr(process, "_handle", None)
    if sys.platform != "win32" or handle is None:
        return
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", ctypes.c_ulonglong * 6),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = kernel32.CreateJobObjectW(None, None)
    info = Extended()
    info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not job or not kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)) \
            or not kernel32.AssignProcessToJobObject(job, wintypes.HANDLE(int(handle))):
        logger.warning("Ollama could not be tied to the app (error %s)", ctypes.get_last_error())
        return
    _server["job"] = job  # kept open for the app's lifetime: closing it ends Ollama


def stop() -> None:
    """App shutdown: end the Ollama the app started (its job, or the process itself)."""
    job, process = _server.pop("job", None), _server.pop("process", None)
    if job is not None:
        import ctypes
        ctypes.WinDLL("kernel32").CloseHandle(job)
    if process is not None and process.poll() is None:
        try:
            process.terminate()
            process.wait(timeout=10)
        except Exception:  # noqa: BLE001 - shutting down: nothing more to do
            pass


def launch_env() -> dict:
    """Ollama listens where the app looks for it: OLLAMA_HOST (Ollama's own variable) from ``OLLAMA_BASE``; its
    models stay in the app's folder (OLLAMA_MODELS), and so does the rest of its "~/.ollama" (its key pair and cache,
    always under the user's home): its home is data/ollama, so they are in data/ollama/.ollama (chủ dự án,
    2026-12-09)."""
    from urllib.parse import urlsplit

    parts = urlsplit(model_router.OLLAMA_BASE)
    host = f"[{parts.hostname}]" if ":" in (parts.hostname or "") else parts.hostname
    home = str(model_router.OLLAMA_HOME)
    return {**os.environ, "OLLAMA_HOST": f"{host}:{parts.port or 11434}", "OLLAMA_MODELS": str(model_router.OLLAMA_MODELS),
            "USERPROFILE": home, "HOME": home}


def wait_until_running(seconds: float = START_WAIT_SECONDS, step: float = 1.0) -> dict:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = model_router.detect_ollama(refresh=True)
        if found["state"] in {"ready", "no_model"}:
            return found
        time.sleep(step)
    raise SetupFailed("Ollama chưa chạy sau 1 phút. Khởi động lại BK-Agent rồi thử lại.")


def check_disk_space(folder: Path | None = None, needed: int = NEEDED_FREE_BYTES, what: str = "tải model") -> None:
    target = folder or model_router.OLLAMA_MODELS
    while not target.exists() and target.parent != target:
        target = target.parent
    free = shutil.disk_usage(target).free
    if free < needed:
        raise SetupFailed(f"Ổ đĩa còn {free / 1024**3:.1f} GB trống; cần khoảng {needed // 1024**3} GB để {what}.")


def pull(model: str, stall_seconds: float = STALL_SECONDS, clock=time.monotonic) -> None:
    """POST /api/pull with progress: the sum of each layer's completed / total bytes. ``Stalled`` when no new byte
    arrives for ``stall_seconds`` (closing the request makes Ollama stop retrying)."""
    import httpx

    base = model_router.OLLAMA_BASE.removesuffix("/v1")
    totals: dict[str, int] = {}
    done: dict[str, int] = {}
    last_bytes, last_change = 0, clock()
    timeout = httpx.Timeout(10.0, read=stall_seconds)
    try:
        with httpx.stream("POST", base + "/api/pull", json={"model": model, "stream": True}, timeout=timeout) as response:
            if response.status_code != 200:
                raise SetupFailed(f"Ollama không tải được model {model} (lỗi {response.status_code}).")
            for line in response.iter_lines():
                if _pull_event(line, totals, done):
                    return
                now_bytes = sum(done.values())
                if now_bytes > last_bytes:
                    last_bytes, last_change = now_bytes, clock()
                    _set(message=f"Đang tải model {model}…",
                         percent=round(now_bytes * 100 / max(1, sum(totals.values()))))
                elif clock() - last_change > stall_seconds:
                    raise Stalled(NETWORK_BLOCKED)
    except httpx.TimeoutException:
        raise Stalled(NETWORK_BLOCKED) from None
    raise SetupFailed("Tải model bị ngắt giữa chừng; bấm lại để tải tiếp (phần đã tải được giữ).")


def _pull_event(line: str, totals: dict, done: dict) -> bool:
    """Read one progress line into ``totals``/``done``; True on "success"."""
    if not line.strip():
        return False
    try:
        event = json.loads(line)
    except ValueError:
        return False
    if event.get("error"):
        raise SetupFailed(f"Ollama báo lỗi khi tải model: {str(event['error'])[:200]}")
    digest = event.get("digest")
    if digest and event.get("total"):
        totals[digest] = int(event["total"])
        done[digest] = int(event.get("completed") or 0)
    return event.get("status") == "success"


def use_model(model: str) -> None:
    """The pulled model answers as the ``ollama`` model (the default unless the student chose another)."""
    model_router.use_ollama_model(model)


# --- models served by this Ollama ----------------------------------------------------------------------------------

def serves(base_url: str) -> bool:
    """``base_url`` is the Ollama on this computer that the app starts (loopback host, OLLAMA_BASE's port)."""
    from urllib.parse import urlsplit

    try:
        mine, theirs = urlsplit(model_router.OLLAMA_BASE), urlsplit(base_url)
        return (theirs.hostname or "") in model_router.LOOPBACK_HOSTS and (theirs.port or 80) == (mine.port or 80)
    except ValueError:
        return False


def is_cloud_model(model_id: str) -> bool:
    """Ollama's cloud models ("…-cloud", "…:cloud") run on ollama.com, not on this computer."""
    return model_id.rsplit(":", 1)[-1].endswith("cloud")


def pulled(model_id: str, names: list[str]) -> bool:
    """Ollama lists names with a tag; a model id without one means ``:latest``."""
    return model_id in names or (":" not in model_id and f"{model_id}:latest" in names)


def usable(item) -> bool:
    """A model on this Ollama answers only while Ollama runs and has pulled it (30 s cache); any other model: True."""
    if not serves(item.base_url) or is_cloud_model(item.model_id):
        return True
    found = model_router.ollama_state()
    return found["state"] == "ready" and pulled(item.model_id, found.get("models", []))


def on_this_computer(task: str, settings: dict | None = None) -> bool:
    """The first model of ``task`` is a model on this Ollama that runs here (not a cloud model)."""
    found = model_router.chain(task, settings)
    return bool(found) and serves(found[0].base_url) and not is_cloud_model(found[0].model_id)


def on_startup() -> None:
    """At app start: Ollama starts with the app when it is in data/ollama and not running. Nothing is downloaded,
    installed or pulled here (that is «Tải về Ollama»). Never in developer mode."""
    if not model_router.active() or sys.platform != "win32":
        return
    if not model_router.OLLAMA_EXE.is_file() or model_router.ollama_state(refresh=True)["state"] != "not_running":
        return
    try:
        logger.info("starting Ollama with the app")
        launch()
        model_router.detect_ollama(refresh=True)
    except SetupFailed as error:
        logger.warning("Ollama could not be started at app start: %s", error)
