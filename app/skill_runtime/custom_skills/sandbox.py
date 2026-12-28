"""Run one script of an uploaded skill in CPython compiled to WebAssembly (WASI), under wasmtime.

docs/user_skill_script_sandbox.md, chosen by the owner on 2026-12-03. The script sees two directories, both read-only:
``/lib`` (the standard library of the pinned runtime) and ``/work`` (a fresh copy of the skill's ``scripts/`` and
``input.json``). WASI gives it no other file, no socket, no subprocess and none of the app's environment variables.
Its stdout and stderr are kept in memory and cut at ``MAX_OUTPUT``; memory is capped by the store, time by epoch
interruption inside a child process (``sandbox_worker.py``) that this module kills at the hard limit or on Stop.
One script runs at a time in the whole app.

The runtime (``python.wasm`` and its ``lib/``) is the CPython WASI build of brettcannon/cpython-wasi-build (Brett Cannon
maintains WASI support in CPython), fetched once from a fixed URL into ``data/python-wasi/`` and checked against a
pinned SHA-256 before it is unpacked. The few approved libraries are pinned the same way (``libraries.py``).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.core.settings import ROOT, settings

VERSION = "3.15.2"
ARCHIVE = f"python-{VERSION}-wasi_sdk-33.zip"
URL = f"https://github.com/brettcannon/cpython-wasi-build/releases/download/v{VERSION}/{ARCHIVE}"
SHA256 = "b8a63559c56760bbdc310dedb74fd69d10bcbafae26b705bea0ad353ad256888"
RUNTIME_ROOT = ROOT / "data" / "python-wasi"  # tests point it elsewhere
# The same Python with zlib in it, built on this computer by scripts/build_sandbox_python.py and kept next to the original
# (owner, 2026-12-28). Without the file, or with SKILL_SANDBOX_ZLIB=false, the original runs.
ZLIB_WASM = "python-zlib.wasm"
ZLIB_WASM_SHA256 = "90998a61b2da41251e7d8707926a090f2c38b2ce3d1de69b3220d1c74f647ad1"

MEMORY = 256 * 1024 * 1024
MAX_OUTPUT = 64 * 1024
DEFAULT_TIMEOUT = 10
MAX_TIMEOUT = 30
POLL = 0.05
GRACE = 10  # seconds past the timeout before the child is killed: start-up and the first compile of python.wasm
WORKER = Path(__file__).resolve().with_name("sandbox_worker.py")

_lock = threading.Lock()  # one script at a time, to bound the memory the sandboxes take
_runtime_lock = threading.Lock()  # one runtime fetch and unpack at a time


class RuntimeMissing(RuntimeError):
    """The pinned runtime is not on this computer and could not be fetched or checked."""


@dataclass(frozen=True)
class RunResult:
    status: str        # ok | error | timeout | output_limit | memory | stopped
    exit_code: int | None
    stdout: str
    stderr: str
    seconds: float


def runtime_dir() -> Path:
    return RUNTIME_ROOT / VERSION


def runtime_ready() -> bool:
    folder = runtime_dir()
    return (folder / "python.wasm").is_file() and (folder / "lib").is_dir()


def has_zlib() -> bool:
    return settings.skill_sandbox_zlib and (runtime_dir() / ZLIB_WASM).is_file()


def _unpack(archive: Path) -> None:
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if digest != SHA256:
        raise RuntimeMissing(f"Bản Python WebAssembly tải về có SHA-256 {digest[:12]}…, không khớp bản đã ghim.")
    target = runtime_dir()
    staging = Path(tempfile.mkdtemp(prefix="python-wasi-", dir=RUNTIME_ROOT))
    try:
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.infolist():
                parts = PurePosixPath(member.filename).parts
                if member.filename.startswith(("/", "\\")) or ".." in parts or ":" in member.filename:
                    raise RuntimeMissing("Gói Python WebAssembly có đường dẫn không hợp lệ.")
            bundle.extractall(staging)
        if target.exists():
            shutil.rmtree(target)
        staging.rename(target)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def ensure_runtime(archive: Path | None = None) -> Path:
    """The runtime folder, unpacked from ``archive`` or downloaded from ``URL``; checked against ``SHA256`` either way.

    One fetch at a time (``_runtime_lock``), into a file of its own: two first runs approved together used to write
    the same archive and remove each other's folder (skills review 2026-12-08)."""
    if runtime_ready():
        return runtime_dir()
    with _runtime_lock:
        if runtime_ready():  # fetched by the run that held the lock
            return runtime_dir()
        return _fetch_runtime(archive)


def _fetch_runtime(archive: Path | None) -> Path:
    RUNTIME_ROOT.mkdir(parents=True, exist_ok=True)
    if archive is None:
        import requests
        handle, name = tempfile.mkstemp(prefix="python-wasi-", suffix=".zip", dir=RUNTIME_ROOT)
        os.close(handle)
        archive = Path(name)
        try:
            with requests.get(URL, stream=True, timeout=(10, 60)) as response:
                response.raise_for_status()
                with archive.open("wb") as out:
                    for chunk in response.iter_content(1 << 20):
                        out.write(chunk)
        except requests.RequestException as error:
            archive.unlink(missing_ok=True)
            raise RuntimeMissing(f"Chưa tải được Python WebAssembly ({type(error).__name__}).") from None
        try:
            _unpack(archive)
        finally:
            archive.unlink(missing_ok=True)
    else:
        _unpack(archive)
    return runtime_dir()


def _child_env() -> dict[str, str]:
    """What the worker process needs to start on this OS, and nothing of the app's secrets (.env is never read
    there either: the worker imports no app module). The script inside sees only the three WASI variables."""
    # PROCESSOR_ARCHITECTURE: wasmtime asks platform.machine(), which reads it when Windows' WMI is busy; without it the
    # worker died as it started ("unsupported architecture", 2026-12-28).
    keep = ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH", "HOME", "LANG", "PROCESSOR_ARCHITECTURE", "PROCESSOR_ARCHITEW6432")
    return {name: os.environ[name] for name in keep if name in os.environ}


def run(files: dict[str, bytes], entry: str, payload: dict, timeout: int = DEFAULT_TIMEOUT,
        stop: threading.Event | None = None, site: Path | None = None) -> RunResult:
    """Run ``entry`` (a name in ``files``, e.g. ``scripts/tinh.py``) with ``/work/input.json`` = ``payload``.
    ``site`` (``libraries.ensure``) is shown read-only at ``/site``, last on ``sys.path``.

    The script runs in a child process (``sandbox_worker.py``): wasmtime's epoch stops wasm code at ``timeout``,
    and this process kills the child at ``timeout + GRACE`` or as soon as ``stop`` is set, so a script blocked in
    a host call (``time.sleep``) cannot outlive its limit or hold the lock (skills review 2026-12-08)."""
    if not runtime_ready():
        raise RuntimeMissing("Chưa có Python WebAssembly trên máy.")
    timeout = max(1, min(int(timeout), MAX_TIMEOUT))
    with _lock:
        work = Path(tempfile.mkdtemp(prefix="skill-script-"))
        started = time.monotonic()
        try:
            for name, content in files.items():
                target = work.joinpath(*PurePosixPath(name).parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
            (work / "input.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            job = json.dumps({"runtime": str(runtime_dir()), "module": ZLIB_WASM if has_zlib() else "python.wasm",
                              "work": str(work), "entry": entry, "timeout": timeout,
                              "site": str(site) if site else None,
                              "memory": MEMORY, "max_output": MAX_OUTPUT, "poll": POLL})
            child = subprocess.Popen([sys.executable, "-I", "-X", "utf8", str(WORKER)], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=_child_env(),
                                     cwd=str(work), text=True, encoding="utf-8",
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            killed: str | None = None
            output = ""
            while True:
                try:
                    output, _ = child.communicate(job, timeout=POLL)
                    break
                except subprocess.TimeoutExpired:
                    job = None  # sent on the first call; a retry keeps reading
                    why = ("stopped" if stop is not None and stop.is_set() else
                           "timeout" if time.monotonic() - started >= timeout + GRACE else None)
                    if why:
                        killed = why
                        child.kill()
                        child.communicate()
                        break
            seconds = round(time.monotonic() - started, 2)
            if killed:
                return RunResult(killed, None, "", "", seconds)
            try:
                result = json.loads(output.strip().splitlines()[-1])
            except (IndexError, ValueError):
                return RunResult("error", child.returncode, "", "Sandbox không khởi động được nên script chưa chạy; hãy thử lại.", seconds)
            code, err = result["code"], result["stderr"]
            if result["reason"]:
                status = result["reason"]
            elif result["out_over"]:
                status = "output_limit"
            elif result["trap"]:
                status = "error"
            elif code not in (0, None):
                status = "memory" if "MemoryError" in err[-2000:] else "error"
            else:
                status = "ok"
            return RunResult(status, code, result["stdout"], err, result["seconds"])
        finally:
            shutil.rmtree(work, ignore_errors=True)
