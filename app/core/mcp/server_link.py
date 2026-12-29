"""The app's link to the MCP server ``mcp_servers`` (its own process at 127.0.0.1:8001; docs/mcp_server_plan.md, bước 4h).

The server's tools are split into topic sub-servers (owner, 2026-12-18; ``mcp_servers/servers.yaml``, folders
``mcp_servers/tools/<server>/<tool>/``). The agent loop calls the reading tools over HTTP (``call``) under the names an
outside agent uses, ``mcp__<server>__<tool>`` (app/core/agent/mcp_tools.py). Each call carries ``KEY`` in the ``X-BK-Agent-Key`` header:
a random key made at each start of the app and handed only to the server process the app starts (``start``, env
``MCP_APP_KEY``), so the student's «Cho agent ngoài gọi» switches, which stop outside agents, do not stop the app's own
loop (owner, 2026-12-16). A developer who runs the server by hand sets the same ``MCP_APP_KEY`` for both processes;
without it the server treats the app as an outside client. The key is never logged nor sent anywhere else.

``manifests()`` reads the tools' ``tool.yaml`` files (name, skills, schema, approval, timeout; ``server``: the
sub-server folder it sits in) without importing the server's code: the server is another process. A failure (server down, error_code from the tool) comes back as data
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

import yaml

from app.core import tracing, win_job
from app.core.paths import HOME, HOME_VARIABLE, PROGRAM

logger = logging.getLogger(__name__)

TOOLS_DIR = PROGRAM / "mcp_servers" / "tools"
# The sub-servers, and the student's «Cho agent ngoài gọi» switches of them: the same two files as the server's
# (mcp_servers/core/config.py), which reads them at each call (mcp_servers/core/switches.py).
SERVERS = PROGRAM / "mcp_servers" / "servers.yaml"
SWITCHES = HOME / "data" / "mcp-switches.json"
SERVER = "mcp_servers"  # the process; its tools are named after their sub-server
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
        for path in sorted(TOOLS_DIR.glob("*/*/tool.yaml")):
            if path.parent.parent.name.startswith(("_", ".")):
                continue
            info = path.stat()
            found.append((path.parent.parent.name, path.parent.name, info.st_mtime_ns, info.st_size))
    return tuple(found)


def manifests() -> dict[str, dict]:
    """{tool name: its tool.yaml plus ``server``, its sub-server}, read again only when a file changed. A file that
    does not parse is left out (the server refuses it too and says why on /readyz)."""
    stamp = _stamp()
    with _lock:
        if _state["stamp"] != stamp:
            found = {}
            for server, folder, _, _ in stamp:
                try:
                    data = yaml.safe_load((TOOLS_DIR / server / folder / "tool.yaml").read_text(encoding="utf-8"))
                except (OSError, yaml.YAMLError):
                    continue
                if isinstance(data, dict) and data.get("name") == folder and folder not in found:
                    found[folder] = {**data, "server": server}
            _state.update(stamp=stamp, manifests=found)
        return _state["manifests"]


def servers() -> dict[str, dict]:
    """{sub-server: {title, description}} of ``servers.yaml``; {} when it cannot be read."""
    try:
        data = yaml.safe_load(SERVERS.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError, UnicodeDecodeError):
        return {}
    return {name: entry for name, entry in data.items() if isinstance(entry, dict)} if isinstance(data, dict) else {}


def server_names() -> set[str]:
    """The sub-servers: those of ``servers.yaml`` and those a tool sits in (an agent name ``mcp__<server>__<tool>``
    with one of them is a tool of mcp_servers, never of a server the student made)."""
    return set(servers()) | {manifest["server"] for manifest in manifests().values()}


def switches() -> dict:
    """{sub-server: True or False} as the student left them; {} (every one off) with no readable file."""
    try:
        found = json.loads(SWITCHES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def switch_on(server: str) -> bool:
    return switches().get(server) is True


def set_switch(server: str, on: bool) -> None:
    """Turn one sub-server's switch on or off (the MCP page); the others stay. KeyError for an unknown sub-server."""
    if server not in servers():
        raise KeyError(server)
    with _lock:
        found = {**switches(), server: bool(on)}
        SWITCHES.parent.mkdir(parents=True, exist_ok=True)
        temporary = SWITCHES.with_suffix(".tmp")
        temporary.write_text(json.dumps(found, indent=2), encoding="utf-8")
        os.replace(temporary, SWITCHES)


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
    sub_server = (manifests().get(tool) or {}).get("server") or ""
    with tracing.observe(f"{SERVER}/{tool}", as_type="tool", input=tracing.content(arguments),
                         metadata={"server": SERVER, "sub_server": sub_server, "endpoint": f"/tools/{tool}"}) as seen:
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
    env = {**os.environ, "MCP_APP_KEY": KEY, HOME_VARIABLE: str(HOME)}
    try:
        process = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "mcp_servers.server"], cwd=str(PROGRAM), env=env,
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
