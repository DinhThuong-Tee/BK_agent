"""Settings of the MCP server process (docs/mcp_server_plan.md).

The app the ``runs: app`` tools forward to is always the local BK-Agent. Its port and this server's are 8000 and 8001
from the repo, where a busy port is reported, never changed (owner, 2026-12-16); the packaged app may take others
(app/core/address.py) and says so in ``BK_AGENT_PORT`` and ``BK_AGENT_MCP_PORT``. From the environment too: ``MCP_STRICT``,
and ``MCP_APP_KEY``, the random key the BK-Agent app makes at each start and passes only to the server process it starts
(app/core/mcp/server_link.py): a call carrying it in the ``X-BK-Agent-Key`` header is the app's own agent loop, which
the student's «Cho agent ngoài gọi» switches do not stop (owner, 2026-12-16, bước 4h). It is never logged. Other
secrets never come through here (a tool lists what it needs in ``env_required`` and reads it itself).
``BK_AGENT_HOME`` is the folder of the user's files, given by the app too.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

PROGRAM = Path(__file__).resolve().parents[2]
SERVER_NAME = "mcp_servers"
VERSION = "0.1.0"
HOST = "127.0.0.1"


def find_home(program: Path, env: Mapping[str, str]) -> Path:
    """The folder of the user's files, by the rule of app/core/paths.py, which this package does not import. A server
    another program starts (stdio) gets no ``BK_AGENT_HOME``, so it must find the folder itself;
    tests/core/test_paths.py holds the two together."""
    chosen = env.get("BK_AGENT_HOME", "").strip()
    if chosen:
        return Path(chosen).resolve()
    if not (program / "release.json").is_file():
        return program
    return Path(env.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "BK-Agent"


def find_ports(program: Path, home: Path, env: Mapping[str, str]) -> tuple[int, int]:
    """(the app's port, this server's). The app tells the server it starts. A server that another program starts (stdio)
    is told nothing: it reads the file where the packaged app keeps its ports; from the repo they never change."""
    ports = {"app": 8000, "mcp": 8001}
    if (program / "release.json").is_file():
        try:
            kept = json.loads((home / "data" / "ports.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            kept = {}
        ports.update({name: kept[name] for name in ports if isinstance(kept, dict) and type(kept.get(name)) is int})
    told = {"app": env.get("BK_AGENT_PORT", ""), "mcp": env.get("BK_AGENT_MCP_PORT", "")}
    ports.update({name: int(port) for name, port in told.items() if port.isdecimal()})
    return ports["app"], ports["mcp"]


HOME = find_home(PROGRAM, os.environ)
APP_PORT, PORT = find_ports(PROGRAM, HOME, os.environ)
APP_URL = f"http://{HOST}:{APP_PORT}"


@dataclass(frozen=True)
class Config:
    tools_dir: Path = PROGRAM / "mcp_servers" / "tools"
    # Package of tools_dir, so a handler is imported under its real module name (tests patch it there); None loads a
    # handler from its file (a temporary tools folder in tests).
    tools_package: str | None = "mcp_servers.tools"
    app_url: str = APP_URL
    strict: bool = False  # CI: a bad manifest fails the start instead of leaving the tool out
    allowed_hosts: tuple[str, ...] = (f"{HOST}:{PORT}", f"localhost:{PORT}")  # Host header (DNS rebinding)
    allowed_origins: tuple[str, ...] = (f"http://{HOST}:{PORT}", f"http://localhost:{PORT}",
                                        APP_URL, f"http://localhost:{APP_PORT}")
    max_input_bytes: int = 256_000
    # A tool may ask for more in its tool.yaml (``max_input_bytes``), never past this: ocr_image takes an image of up to
    # 5 MB as base64, as the app's tool did (S10, bước 4e).
    max_tool_input_bytes: int = 8_000_000
    max_output_chars: int = 100_000  # longer results go to a file in results_dir, linked from the answer
    default_timeout_s: float = 30.0
    max_timeout_s: float = 600.0  # a portal read may wait for the student to sign in in Chrome
    # A drafting tool (approval: draft) waits for «Cho phép một lần» (3 min), then for each «Tiếp tục» of a
    # registration (sign-in, reCAPTCHA: up to 15 min each); owner, 2026-12-16: synchronous, its own cap.
    max_draft_timeout_s: float = 3600.0
    workers: int = 16
    upstream_timeout_s: float = 30.0
    results_dir: Path = HOME / "data" / "mcp_results"
    # The topic sub-servers (folders of tools_dir), and the user's «Cho agent ngoài gọi» switches (core/switches.py).
    servers_file: Path = PROGRAM / "mcp_servers" / "servers.yaml"
    switches_file: Path = HOME / "data" / "mcp-switches.json"
    allowed_roots: tuple[Path, ...] = (HOME / "data",)  # sandbox.resolve: the only folders a path argument may name
    app_key: str | None = None  # MCP_APP_KEY: the app's own calls (no switch); None = every caller is from outside


def from_env(env: Mapping[str, str] | None = None) -> Config:
    env = os.environ if env is None else env
    key = env.get("MCP_APP_KEY", "").strip()
    return Config(strict=env.get("MCP_STRICT", "").strip().lower() == "true", app_key=key if len(key) >= 32 else None)
