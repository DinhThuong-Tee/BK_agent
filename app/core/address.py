"""Where the app and its MCP server listen on this computer (docs/packaging_plan.md, bước 8c).

Run from the repo the two ports are fixed, 8000 and 8001: a busy port is reported, never changed (owner), and a Google
client of type Web is registered for 8000. The packaged app has nobody to report to, so at each start ``choose`` takes
the first free of: the port it had last time, the usual one, one Windows gives. It keeps the choice in ``PORTS_FILE``,
because the window files its own storage (theme, open conversation) under the address.

The ports are known only after ``choose``, so ask the functions here when an address is needed and never keep one in a
constant. The MCP server does not import ``app``: the server the app starts gets both ports in the environment
(``environment``), and one that another program starts (stdio) reads ``PORTS_FILE`` (mcp_servers/core/config.py).
"""
from __future__ import annotations

import json
import logging
import socket

from app.core.files import put_in_place
from app.core.paths import HOME, PACKAGED

logger = logging.getLogger(__name__)
HOST = "127.0.0.1"
USUAL = {"app": 8000, "mcp": 8001}
WEB_PORT = 80  # the browser's address http://bk-agent.localhost, when no other program holds it (desktop/shell.py)
PORTS_FILE = HOME / "data" / "ports.json"
VARIABLES = {"app": "BK_AGENT_PORT", "mcp": "BK_AGENT_MCP_PORT"}

_ports = dict(USUAL)


def app_port() -> int:
    return _ports["app"]


def mcp_port() -> int:
    return _ports["mcp"]


def app_url() -> str:
    """The app's page and API, without a trailing slash."""
    return f"http://{HOST}:{app_port()}"


def mcp_url() -> str:
    return f"http://{HOST}:{mcp_port()}"


def app_origins() -> tuple[str, str]:
    """The two ways to write the app's own address."""
    return app_url(), f"http://localhost:{app_port()}"


def own_ports() -> set[int]:
    """The ports of this computer that lead back to the app or to its MCP server."""
    return {WEB_PORT, app_port(), mcp_port()}


def environment() -> dict[str, str]:
    """What the MCP server the app starts is told."""
    return {VARIABLES[name]: str(port) for name, port in _ports.items()}


def port_free(port: int, host: str = HOST) -> bool:
    """True when nothing listens on ``host:port`` (exclusive bind, so a server sharing the port is noticed too). A port
    Windows keeps for itself (Hyper-V's reserved ranges) counts as taken."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            probe.bind((host, port))
        except OSError:
            return False
    return True


def _given_by_windows(taken: set[int]) -> int:
    while True:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind((HOST, 0))
            port = probe.getsockname()[1]
        if port not in taken:
            return port


def saved() -> dict[str, int]:
    """The ports of the last start; what is missing or not a port is left out."""
    try:
        found = json.loads(PORTS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(found, dict):
        return {}
    return {name: found[name] for name in USUAL if type(found.get(name)) is int and 1024 <= found[name] <= 65535}


def choose(packaged: bool = PACKAGED) -> None:
    """Settle both ports for this run. Nothing to choose when the app runs from the repo."""
    if not packaged:
        _ports.update(USUAL)
        return
    last = saved()
    chosen: dict[str, int] = {}
    for name, usual in USUAL.items():
        wanted = [port for port in (last.get(name), usual) if port and port not in chosen.values()]
        chosen[name] = next((port for port in wanted if port_free(port)), None) or _given_by_windows(
            {*chosen.values(), *USUAL.values()})
    _ports.update(chosen)
    if chosen != last:
        logger.info("Address: app on port %s, MCP server on port %s", chosen["app"], chosen["mcp"])
        try:
            PORTS_FILE.parent.mkdir(parents=True, exist_ok=True)
            temporary = PORTS_FILE.with_suffix(".tmp")
            temporary.write_text(json.dumps(chosen), encoding="utf-8")
            put_in_place(temporary, PORTS_FILE)
        except OSError:
            logger.warning("Address: could not save %s", PORTS_FILE, exc_info=True)
