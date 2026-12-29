"""The app's link to the MCP server ``mcp_servers`` (its own process; docs/mcp_server_plan.md, bước 4h).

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
Windows job that ends it with the app (``win_job``). Its port, like the app's, comes from app/core/address.py; when it is
taken after all, that is logged and no second server starts. One that ends by itself is opened again (``keep_open``).
Tests and the agent eval put an in-process server behind ``use(client)``."""
from __future__ import annotations

import json
import logging
import os
import secrets
import subprocess
import sys
import threading
import time

import yaml

from app.core import address, tracing, win_job
from app.core.files import put_in_place
from app.core.paths import HOME, HOME_VARIABLE, PROGRAM

logger = logging.getLogger(__name__)

TOOLS_DIR = PROGRAM / "mcp_servers" / "tools"
# The sub-servers, and the student's «Cho agent ngoài gọi» switches of them: the same two files as the server's
# (mcp_servers/core/config.py), which reads them at each call (mcp_servers/core/switches.py).
SERVERS = PROGRAM / "mcp_servers" / "servers.yaml"
SWITCHES = HOME / "data" / "mcp-switches.json"
SERVER = "mcp_servers"  # the process; its tools are named after their sub-server
HEADER = "X-BK-Agent-Key"
KEY = os.environ.get("MCP_APP_KEY", "").strip() or secrets.token_urlsafe(32)
DOWN = ("Phần công cụ của BK-Agent (server MCP mcp_servers) chưa chạy. App tự mở lại phần này trong ít giây; nếu vẫn vậy, "
        "vào Cài đặt → Ứng dụng → Kiểm tra máy.")
READY_TIMEOUT = 2.0
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
PORT_WAIT = 5.0
AGAIN, WITHIN = 3, 600.0  # a server that ends by itself is opened again so many times in so many seconds

_state: dict = {"client": None, "process": None, "job": None, "stamp": None, "manifests": {}}
_opened_again: list[float] = []
_lock = threading.Lock()
_opening = threading.Lock()  # the button and the background job may both open it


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
        put_in_place(temporary, SWITCHES)


def use(client) -> None:
    """Tests and the eval: calls go to ``client`` (an in-process server, base URL included); None: the real one."""
    _state["client"] = client


def _client():
    import httpx  # here, not at import: the app starts without an HTTP client library (tests/desktop_shell)

    with _lock:
        if _state["client"] is None:
            _state["client"] = httpx.Client(base_url=address.mcp_url(), follow_redirects=False)
        return _state["client"]


def _failure(text: str, code: str = "UNAVAILABLE") -> dict:
    return {"failed": True, "data": None, "text": text, "code": code}


def call(tool: str, arguments: dict) -> dict:
    """Run one tool of the server: ``{'failed', 'data', 'text', 'code'}``; ``data`` is its structured result,
    ``text`` the message (and hint) of a failure. In the turn's trace it is a span under the agent's tool span
    (app/core/tracing.py ``within``): the request to the server, its outcome, and a failure as ERROR with its message."""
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


def start() -> bool:
    """Open the server with the app (desktop shell). False when it was not opened: port busy or launch failed."""
    if _state["process"] is not None:
        return True
    if not address.port_free(address.mcp_port()):
        logger.warning("MCP server: port %s is busy, not starting another one", address.mcp_port())
        return False
    env = {**os.environ, "MCP_APP_KEY": KEY, HOME_VARIABLE: str(HOME), **address.environment()}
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


def keep_open() -> None:
    """The background job (app/main.py): open the server again when it ended by itself. Not for ever: one that ends right
    after each start has a fault that starting it does not mend."""
    process = _state["process"]
    if process is None or process.poll() is None:
        return
    now = time.monotonic()
    _opened_again[:] = [then for then in _opened_again if now - then < WITHIN]
    if len(_opened_again) < AGAIN:
        _opened_again.append(now)
        logger.error("MCP server: ended by itself with %s, opening it again (%s of %s)", process.poll(), len(_opened_again), AGAIN)
        _open_again()
        if len(_opened_again) == AGAIN:
            logger.error("MCP server: next time it stays closed until the student opens it (Kiểm tra máy)")


def restart(wait: float = 20.0) -> bool:
    """The button of the student's check of this computer (app/core/checkup.py): True once the server answers."""
    _opened_again.clear()
    if not _open_again():
        return False
    deadline = time.monotonic() + wait
    while readiness() is None:
        if time.monotonic() >= deadline or _state["process"].poll() is not None:
            return False
        time.sleep(0.2)
    return True


def _open_again() -> bool:
    with _opening:
        stop()
        deadline = time.monotonic() + PORT_WAIT
        while not address.port_free(address.mcp_port()) and time.monotonic() < deadline:
            time.sleep(0.1)  # Windows gives the port back a moment after the process that had it
        return start()


def stop() -> None:
    """App shutdown: end the server the app started (its job, or the process itself)."""
    job, process = _state["job"], _state["process"]
    _state.update(job=None, process=None)
    win_job.close(job)
    if process is not None:
        try:
            if job is None and process.poll() is None:
                process.terminate()
            process.wait(timeout=10)  # closing the job only asks Windows to end it
        except Exception:  # noqa: BLE001 - shutting down: nothing more to do
            pass


def text_of(data: dict) -> str:
    """A tool's result as text for the model: its ``text`` field, else the whole result as JSON."""
    text = data.get("text") if isinstance(data, dict) else None
    return text if isinstance(text, str) and text else json.dumps(data, ensure_ascii=False)
