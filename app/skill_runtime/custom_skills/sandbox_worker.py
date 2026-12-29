"""The child process of sandbox.run: runs one script of an uploaded skill under wasmtime and prints the result.

Started by ``sandbox.run`` as ``python -I -X utf8 sandbox_worker.py`` with a JSON job on stdin; prints one JSON
line on stdout. It imports nothing of the app (no settings, no .env): only the standard library and wasmtime.
It runs in its own process so the parent can kill it: epoch interruption only stops wasm code, and a script blocked
in a host call (``time.sleep(3600)``, a WASI poll) would otherwise ignore the timeout and Stop (skills review
2026-12-08). The parent fills and removes the work folder; the script reaches it through WASI and may write in it, up to a quota.

Job: {"runtime": folder with lib/ and the .wasm file named by "module", "cache": folder for the compiled module, "work": folder mounted at /work, "entry": "scripts/x.py",
"timeout": seconds, "memory": bytes, "max_output": bytes, "poll": seconds, "args": list of strings or null,
"stdin": name of a file in the work folder, "site": folder of the approved libraries mounted at /site or null, "max_written": bytes and "max_files": count the script may add}. With ``args`` the entry runs as a command line in /work.
Result: {"reason": "timeout"|"output_limit"|"disk_limit"|null, "code": int|null, "trap": bool, "stdout": str, "stderr": str,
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


# A command-line script expects to be started in its folder, with its own folder first on sys.path (-I leaves it out).
COMMAND_LINE = """import os, runpy, sys
sys.argv = sys.argv[1:]
os.chdir('/work')
sys.path.insert(0, os.path.dirname(sys.argv[0]))
runpy.run_path(sys.argv[0], run_name='__main__')
"""
# A script that reads input.json, when it uses an approved library.
WITH_SITE = "import runpy, sys\nsys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name='__main__')\n"
# Last on the path: a library never hides a module of the standard library or of the skill.
SITE = "import sys; sys.path.append('/site')\n"


ENV = [("PYTHONHOME", "/lib"), ("PYTHONDONTWRITEBYTECODE", "1"), ("PYTHONIOENCODING", "utf-8"),
       # Many scripts ask for the home or the temporary folder as they load: both are the run's own work folder.
       ("HOME", "/work"), ("TMPDIR", "/work/.tmp")]


def used(folder: str) -> tuple[int, int]:
    """(bytes, entries) of a folder, links not followed; what vanishes meanwhile counts as nothing."""
    size = count = 0
    pending = [folder]
    while pending:
        try:
            with os.scandir(pending.pop()) as entries:
                for entry in entries:
                    count += 1
                    if entry.is_dir(follow_symlinks=False):
                        pending.append(entry.path)
                    else:
                        size += os.stat(entry.path, follow_symlinks=False).st_size
        except OSError:
            continue
    return size, count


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


def load_module(wasmtime, engine, source: Path, cache: Path):
    """The .wasm file compiled once and kept as a serialized module in ``cache`` (compiling takes about 1.5 s a run).

    The cache is written by this app only, and keyed by the wasmtime version: a module serialized by another
    version is refused by wasmtime and compiled again."""
    try:
        from importlib.metadata import version as installed
        version = installed("wasmtime")
    except Exception:  # metadata missing: no cache rather than a cache another version may have written
        return wasmtime.Module.from_file(engine, str(source))
    cached = cache / f"{source.stem}-wasmtime-{version}.cwasm"
    if cached.is_file():
        try:
            return wasmtime.Module.deserialize_file(engine, str(cached))
        except wasmtime.WasmtimeError:
            pass
    module = wasmtime.Module.from_file(engine, str(source))
    try:
        cache.mkdir(parents=True, exist_ok=True)
        handle, temp = tempfile.mkstemp(prefix="python-", suffix=".cwasm.tmp", dir=cache)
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
    module = load_module(wasmtime, engine, runtime / job["module"], Path(job["cache"]))
    out, err = Capture(int(job["max_output"])), Capture(int(job["max_output"]))
    wasi = wasmtime.WasiConfig()
    entry = f"/work/{job['entry']}"
    site = job.get("site")
    if job.get("args") is None:
        wasi.argv = ["python", "-I", "-S", "-B", *(["-c", SITE + WITH_SITE] if site else []), entry]
    else:
        wasi.argv = ["python", "-I", "-S", "-B", "-c", (SITE if site else "") + COMMAND_LINE, entry, *job["args"]]
        wasi.stdin_file = str(work / job["stdin"])
    wasi.env = ENV
    wasi.preopen_dir(str(runtime / "lib"), "/lib", False)
    if site:
        wasi.preopen_dir(site, "/site", False)
    wasi.preopen_dir(str(work), "/work", True)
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

    folder = ("\\\\?\\" if os.name == "nt" else "") + str(work)  # sees names Windows would change ("b.")
    size, count = used(folder)

    def too_much() -> bool:
        now_size, now_count = used(folder)
        return now_size - size > int(job["max_written"]) or now_count - count > int(job["max_files"])

    def watch():
        while not finished.wait(poll):
            why = ("timeout" if time.monotonic() - started >= timeout else
                   "output_limit" if out.over or err.over else "disk_limit" if too_much() else None)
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
