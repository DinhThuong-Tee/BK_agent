"""How long the desktop app takes to start, measured without opening a window or touching the outside world.

Each run is a fresh ``python -X utf8`` process that does what ``bk_agent.py`` (``desktop/shell.py main``) does before
and after the window appears, and prints a time mark at each step, counted from the moment the parent started the
process (so the interpreter's own start is included):

- ``shell``: the modules ``main`` imports before the window (pywebview, the tray, the Telegram reminder module, …);
- ``app``: ``import app.main`` (in the real app ``uvicorn`` does it in its thread once the window shows the splash);
- ``ready``: ``uvicorn`` started (``Backend.wait_ready``), the moment the window loads the chat page;
- ``health``: the first ``GET /health`` answered (the chat page asks it at once; it needs the regulation passages).

Nothing outside the process is started: the Telegram reminder worker, Ollama and the QLĐT browser close are replaced
by no-ops, and the server listens on a free port chosen by the OS, never 8000 (an app on 8000 is left alone). The
student-QA warm-up runs as in the app (a background thread). ``--importtime`` also writes the slowest imports of
``import app.main`` (``python -X importtime``, cumulative ms). ``--save`` / ``--compare`` keep and compare reports.

Usage: .venv\\Scripts\\python.exe -X utf8 scripts/measure_desktop_startup.py [--runs 5] [--importtime]
       [--save report.json] [--compare old.json]
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKS = (("shell", "Import của vỏ (trước cửa sổ)"), ("app", "Import app.main"), ("ready", "Server sẵn sàng"),
         ("health", "GET /health đầu tiên"))

CHILD = r"""
import sys, time, urllib.request
START = float(sys.argv[1])
def mark(name):
    print(f"MARK {name} {time.time() - START:.4f}", flush=True)
sys.path.insert(0, sys.argv[2])
import desktop.shell as shell
from run_local import configure_logging
import webview
from app.core import desktop_events
from app.skill_runtime.personal_calendar import telegram_calendar
from desktop import autostart
from desktop.bridge import DesktopApi, save_dialog
from desktop.tray import Controller, build_icon
mark("shell")
import app.main
mark("app")
from app.core.models import ollama as ollama_setup
noop = lambda *args, **kwargs: None
telegram_calendar.start_worker = telegram_calendar.stop_worker = noop
ollama_setup.on_startup = ollama_setup.stop = noop
app.main.close_portal = noop
backend = shell.Backend(port=0)
backend.start()
if not backend.wait_ready(step=0.01):
    raise SystemExit("the server did not start")
mark("ready")
port = backend.server.servers[0].sockets[0].getsockname()[1]
urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=120).read()
mark("health")
backend.stop()
"""


def run_once() -> dict[str, float]:
    start = time.time()
    result = subprocess.run([sys.executable, "-X", "utf8", "-c", CHILD, repr(start), str(ROOT)], cwd=ROOT,
                            capture_output=True, text=True, encoding="utf-8", timeout=600)
    marks = {}
    for line in result.stdout.splitlines():
        if line.startswith("MARK "):
            _, name, seconds = line.split()
            marks[name] = float(seconds)
    if len(marks) != len(MARKS):
        raise SystemExit(f"the measurement did not finish:\n{result.stdout}\n{result.stderr[-3000:]}")
    return marks


def import_times(limit: int = 25) -> list[tuple[str, int]]:
    result = subprocess.run([sys.executable, "-X", "utf8", "-X", "importtime", "-c", "import app.main"], cwd=ROOT,
                            capture_output=True, text=True, encoding="utf-8", timeout=600)
    rows = []
    for line in result.stderr.splitlines():
        if not line.startswith("import time:") or "cumulative" in line:
            continue
        _own, cumulative, name = line.removeprefix("import time:").split("|")  # "  own |  cumulative | name"
        rows.append((name.strip(), int(cumulative) // 1000))
    return sorted(rows, key=lambda row: -row[1])[:limit]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--importtime", action="store_true")
    parser.add_argument("--save", type=Path)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    runs = [run_once() for _ in range(args.runs)]
    report = {"runs": runs, "median": {name: statistics.median(run[name] for run in runs) for name, _ in MARKS}}
    if args.importtime:
        report["imports"] = import_times()
    old = json.loads(args.compare.read_text(encoding="utf-8")) if args.compare else None
    print("| Mốc | " + ("Trước | Sau |" if old else "Trung vị |") + " Các lần chạy (s) |")
    print("|---|" + ("---|---|" if old else "---|") + "---|")
    for name, label in MARKS:
        now = f"{report['median'][name]:.2f}"
        cells = f"{old['median'][name]:.2f} | {now}" if old else now
        print(f"| {label} | {cells} | {' / '.join(f'{run[name]:.2f}' for run in runs)} |")
    for name, ms in report.get("imports", []):
        print(f"{ms:6d} ms  {name}")
    if args.save:
        args.save.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
