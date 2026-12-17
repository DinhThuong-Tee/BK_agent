"""The app's link to the MCP server ``mcp_servers`` (its own process at 127.0.0.1:8001; docs/mcp_server_plan.md, bước 4h).

The agent loop calls the server's reading tools over HTTP (``call``) under the names an outside agent uses,
``mcp__mcp_servers__<tool>`` (app/core/agent/mcp_tools.py). Each call carries ``KEY`` in the ``X-BK-Agent-Key`` header:
a random key made at each start of the app and handed only to the server process the app starts (``start``, env
``MCP_APP_KEY``), so the student's «Cho agent ngoài gọi» switches, which stop outside agents, do not stop the app's own
loop (owner, 2026-12-16). A developer who runs the server by hand sets the same ``MCP_APP_KEY`` for both processes;
without it the server treats the app as an outside client. The key is never logged nor sent anywhere else.

``manifests()`` reads the tools' ``tool.yaml`` files (name, skills, schema, approval, timeout) without importing the
server's code: the server is another process. A failure (server down, error_code from the tool) comes back as data
for the loop to tell the model; it never raises.

``start``/``stop``: the desktop shell (desktop/shell.py) opens the server with the app, without a window and in a
Windows job that ends it with the app (``win_job``); a busy port 8001 is logged and left alone (never another port).
Tests and the agent eval put an in-process server behind ``use(client)``."""
from __future__ import annotations

import json
import logging
import os
import secrets
import socket
import subprocess
import sys
import threading
from pathlib import Path

import yaml

from app.core import tracing, win_job

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[3]
TOOLS_DIR = ROOT / "mcp_servers" / "tools"
SWITCHES = ROOT / "mcp_servers" / "switches.yaml"  # «Cho agent ngoài gọi» of each group (mcp_servers/core/switches.py)
SERVER = "mcp_servers"
HOST, PORT = "127.0.0.1", 8001
URL = f"http://{HOST}:{PORT}"
HEADER = "X-BK-Agent-Key"
KEY = os.environ.get("MCP_APP_KEY", "").strip() or secrets.token_urlsafe(32)
DOWN = (f"Server MCP mcp_servers chưa chạy ở {HOST}:{PORT}: mở lại app BK-Agent (app tự mở server), hoặc chạy "
        "`python -X utf8 -m mcp_servers.server`.")
READY_TIMEOUT = 2.0
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_state: dict = {"client": None, "process": None, "job": None, "stamp": None, "manifests": {}}
_lock = threading.Lock()


def _stamp() -> tuple:
    found = []
    if TOOLS_DIR.is_dir():
        for path in sorted(TOOLS_DIR.glob("*/tool.yaml")):
            info = path.stat()
            found.append((path.parent.name, info.st_mtime_ns, info.st_size))
    return tuple(found)


def manifests() -> dict[str, dict]:
    """{tool name: its tool.yaml}, read again only when a file changed. A file that does not parse is left out (the
    server refuses it too and says why on /readyz)."""
    stamp = _stamp()
    with _lock:
        if _state["stamp"] != stamp:
            found = {}
            for folder, _, _ in stamp:
                try:
                    data = yaml.safe_load((TOOLS_DIR / folder / "tool.yaml").read_text(encoding="utf-8"))
                except (OSError, yaml.YAMLError):
                    continue
                if isinstance(data, dict) and data.get("name") == folder:
                    found[folder] = data
            _state.update(stamp=stamp, manifests=found)
        return _state["manifests"]


def switch_groups() -> dict[str, dict]:
    """{group: {title, description, external}} of the server's switch file, read as the server reads it; {} when it
    cannot be read (every group then counts as off)."""
    try:
        data = yaml.safe_load(SWITCHES.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeDecodeError):
        return {}
    return {name: entry for name, entry in data.items() if isinstance(entry, dict)} if isinstance(data, dict) else {}


def switch_on(group: str) -> bool:
    return switch_groups().get(group, {}).get("external") is True


def set_switch(group: str, on: bool) -> dict:
    """Turn one group's switch on or off (the MCP page); the file's comment and the other groups stay. KeyError for a
    group the file does not have."""
    with _lock:
        text = SWITCHES.read_text(encoding="utf-8")
        groups = yaml.safe_load(text)
        if not isinstance(groups, dict) or not isinstance(groups.get(group), dict):
            raise KeyError(group)
        groups[group]["external"] = bool(on)
        header = "".join(line for line in text.splitlines(keepends=True) if line.startswith("#"))
        temporary = SWITCHES.with_suffix(".yaml.tmp")
        temporary.write_text(header + yaml.safe_dump(groups, allow_unicode=True, sort_keys=False, width=120),
                             encoding="utf-8")
        os.replace(temporary, SWITCHES)
    return groups[group]


def use(client) -> None:
    """Tests and the eval: calls go to ``client`` (an in-process server, base URL included); None: the real 8001."""
    _state["client"] = client


def _client():
    import httpx  # here, not at import: the app starts without an HTTP client library (tests/desktop_shell)

    with _lock:
        if _state["client"] is None:
            _state["client"] = httpx.Client(base_url=URL, follow_redirects=False)
        return _state["client"]


def _failure(text: str, code: str = "UNAVAILABLE") -> dict:
    return {"failed": True, "data": None, "text": text, "code": code}


def call(tool: str, arguments: dict) -> dict:
    """Run one tool of the server: ``{'failed', 'data', 'text', 'code'}``; ``data`` is its structured result,
    ``text`` the message (and hint) of a failure. In the turn's trace it is a span under the agent's tool span
    (app/core/tracing.py ``within``): the request to 8001, its outcome, and a failure as ERROR with its message."""
    with tracing.observe(f"{SERVER}/{tool}", as_type="tool", input=tracing.content(arguments),
                         metadata={"server": SERVER, "endpoint": f"/tools/{tool}"}) as seen:
        answer = _call(tool, arguments)
        if answer["failed"]:
            seen.update(level="ERROR", status_message=f"{answer['code']}: {tracing.redact(answer['text'])[:500]}"
                        if tracing.full_content() else answer["code"], metadata={"code": answer["code"]})
        else:
            seen.update(output=tracing.content(answer["data"]))
        return answer


def _call(tool: str, arguments: dict) -> dict:
    import httpx

    manifest = manifests().get(tool) or {}
    timeout = float(manifest.get("timeout_s") or 30) + 10
    try:
        response = _client().post(f"/tools/{tool}", json=arguments, headers={HEADER: KEY}, timeout=timeout)
    except httpx.TimeoutException:
        return _failure(f"Tool {tool} của server mcp_servers không trả lời kịp.", "TIMEOUT")
    except httpx.TransportError:
        return _failure(DOWN)
    try:
        body = response.json()
    except ValueError:
        return _failure(f"Server mcp_servers trả lời lạ (HTTP {response.status_code}).")
    if not isinstance(body, dict):
        return _failure(f"Server mcp_servers trả lời lạ (HTTP {response.status_code}).")
    if body.get("ok") is True and response.status_code == 200 and isinstance(body.get("result"), dict):
        return {"failed": False, "data": body["result"], "text": "", "code": ""}
    error = body.get("error") if isinstance(body.get("error"), dict) else {}
    message = error.get("message") or body.get("detail") or f"HTTP {response.status_code}"
    hint = error.get("hint")
    return _failure(f"{message} {hint}".strip() if hint else str(message), str(error.get("error_code") or "UNAVAILABLE"))


def readiness() -> dict | None:
    """The server's ``/readyz`` (tools served, tools left out with why, the app upstream), or None when it does not
    answer: the MCP page's status of the server. A short timeout, so the page never waits on a server that is down."""
    import httpx

    try:
        response = _client().get("/readyz", timeout=READY_TIMEOUT)
        body = response.json()
    except (httpx.HTTPError, ValueError):
        return None
    return body if isinstance(body, dict) else None


def _port_free() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind((HOST, PORT))
        except OSError:
            return False
    return True


def start() -> bool:
    """Open the server with the app (desktop shell). False when it was not opened: port busy or launch failed."""
    if _state["process"] is not None:
        return True
    if not _port_free():
        logger.warning("MCP server: port %s:%s is busy, not starting another one (never another port)", HOST, PORT)
        return False
    env = {**os.environ, "MCP_APP_KEY": KEY}
    try:
        process = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "mcp_servers.server"], cwd=str(ROOT), env=env,
                                   creationflags=NO_WINDOW, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, close_fds=True)
    except OSError:
        logger.exception("MCP server: could not start")
        return False
    _state["process"] = process
    _state["job"] = win_job.tie(process, "MCP server")
    logger.info("MCP server: started (pid %s)", process.pid)
    return True


def stop() -> None:
    """App shutdown: end the server the app started (its job, or the process itself)."""
    job, process = _state.pop("job", None), _state.pop("process", None)
    _state["job"] = _state["process"] = None
    win_job.close(job)
    if process is not None and process.poll() is None:
        try:
            process.terminate()
            process.wait(timeout=10)
        except Exception:  # noqa: BLE001 - shutting down: nothing more to do
            pass


def text_of(data: dict) -> str:
    """A tool's result as text for the model: its ``text`` field, else the whole result as JSON."""
    text = data.get("text") if isinstance(data, dict) else None
    return text if isinstance(text, str) and text else json.dumps(data, ensure_ascii=False)
