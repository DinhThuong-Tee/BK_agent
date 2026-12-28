"""The child process of sandbox.run: runs one script of an uploaded skill under wasmtime and prints the result.

Started by ``sandbox.run`` as ``python -I -X utf8 sandbox_worker.py`` with a JSON job on stdin; prints one JSON
line on stdout. It imports nothing of the app (no settings, no .env): only the standard library and wasmtime.
It runs in its own process so the parent can kill it: epoch interruption only stops wasm code, and a script blocked
in a host call (``time.sleep(3600)``, a WASI poll) would otherwise ignore the timeout and Stop (skills review
2026-12-08). The parent writes and removes the work folder; this process only reads it through WASI.

Job: {"runtime": folder with lib/ and the .wasm file named by "module", "work": folder mounted at /work, "entry": "scripts/x.py",
"timeout": seconds, "site": folder of the approved libraries mounted at /site or null, "memory": bytes, "max_output": bytes, "poll": seconds}.
Result: {"reason": "timeout"|"output_limit"|null, "code": int|null, "trap": bool, "stdout": str, "stderr": str,
"out_over": bool, "seconds": float}.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path


# A script that reads input.json, when it uses an approved library.
WITH_SITE = "import runpy, sys\nsys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name='__main__')\n"
# Last on the path: a library never hides a module of the standard library or of the skill.
SITE = "import sys; sys.path.append('/site')\n"


class Capture:
    """stdout or stderr in memory, cut at ``limit``; ``over`` once the script wrote more."""

    def __init__(self, limit: int):
        self.limit = limit
        self.data = bytearray()
        self.over = False

    def write(self, chunk: bytes) -> int:
        room = self.limit - len(self.data)
        if len(chunk) > room:
            self.over = True
        self.data += chunk[:max(room, 0)]
        return len(chunk)

    def text(self) -> str:
        return self.data.decode("utf-8", errors="replace")


def load_module(wasmtime, engine, source: Path):
    """The .wasm file compiled once and kept as a serialized module next to it (compiling takes about 1.5 s a run).

    The cache is written by this app only, and keyed by the wasmtime version: a module serialized by another
    version is refused by wasmtime and compiled again."""
    try:
        from importlib.metadata import version as installed
        version = installed("wasmtime")
    except Exception:  # metadata missing: no cache rather than a cache another version may have written
        return wasmtime.Module.from_file(engine, str(source))
    cached = source.with_name(f"{source.stem}-wasmtime-{version}.cwasm")
    if cached.is_file():
        try:
            return wasmtime.Module.deserialize_file(engine, str(cached))
        except wasmtime.WasmtimeError:
            pass
    module = wasmtime.Module.from_file(engine, str(source))
    try:
        handle, temp = tempfile.mkstemp(prefix="python-", suffix=".cwasm.tmp", dir=source.parent)
        with os.fdopen(handle, "wb") as out:
            out.write(module.serialize())
        os.replace(temp, cached)
    except OSError:
        pass  # the cache only saves time
    return module


def main() -> int:
    import wasmtime
    job = json.loads(sys.stdin.read())
    runtime, work = Path(job["runtime"]), Path(job["work"])
    timeout, poll = float(job["timeout"]), float(job["poll"])
    config = wasmtime.Config()
    config.epoch_interruption = True
    engine = wasmtime.Engine(config)
    module = load_module(wasmtime, engine, runtime / job["module"])
    out, err = Capture(int(job["max_output"])), Capture(int(job["max_output"]))
    wasi = wasmtime.WasiConfig()
    site = job.get("site")
    wasi.argv = ["python", "-I", "-S", "-B", *(["-c", SITE + WITH_SITE] if site else []), f"/work/{job['entry']}"]
    wasi.env = [("PYTHONHOME", "/lib"), ("PYTHONDONTWRITEBYTECODE", "1"), ("PYTHONIOENCODING", "utf-8")]
    wasi.preopen_dir(str(runtime / "lib"), "/lib", False)
    if site:
        wasi.preopen_dir(site, "/site", False)
    wasi.preopen_dir(str(work), "/work", False)
    wasi.stdout_custom = out.write
    wasi.stderr_custom = err.write
    store = wasmtime.Store(engine)
    store.set_limits(memory_size=int(job["memory"]))
    store.set_wasi(wasi)
    store.set_epoch_deadline(1)
    linker = wasmtime.Linker(engine)
    linker.define_wasi()
    started = time.monotonic()
    finished = threading.Event()
    reason: list[str] = []

    def watch():
        while not finished.wait(poll):
            why = ("timeout" if time.monotonic() - started >= timeout else
                   "output_limit" if out.over or err.over else None)
            if why:
                reason.append(why)
                engine.increment_epoch()
                return

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    code: int | None = None
    trap = False
    try:
        instance = linker.instantiate(store, module)
        instance.exports(store)["_start"](store)
        code = 0
    except wasmtime.ExitTrap as exit_trap:
        code = exit_trap.code
    except (wasmtime.Trap, wasmtime.WasmtimeError):
        trap = True
    finally:
        finished.set()
        watcher.join()
    result = {"reason": reason[0] if reason else None, "code": code, "trap": trap, "stdout": out.text(),
              "stderr": err.text()[-4000:], "out_over": out.over or err.over,
              "seconds": round(time.monotonic() - started, 2)}
    sys.stdout.write(json.dumps(result, ensure_ascii=True) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
