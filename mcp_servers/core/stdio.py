"""MCP over stdio for the server ``mcp_servers`` (decision D2 in mcp_servers/DECISIONS.md):

    .\\.venv\\Scripts\\python.exe -X utf8 -m mcp_servers.server --stdio

For a client that starts the server itself (Claude Code ``"type": "stdio"``). Each line on stdin is one JSON-RPC
message, each answer one line on stdout (UTF-8, no embedded newline); a notification gets no line. Logs stay on stderr
(``core/logging``), so stdout carries nothing but answers. A line over the limit, or one that is not JSON, gets a
parse error with id null, as the HTTP route answers; a batch is refused by ``protocol.handle``. No port is opened:
tools that run in the app (``runs: app``) still call it at its address (``core/config``).
"""
from __future__ import annotations

import json
from typing import BinaryIO

from mcp_servers.core import protocol
from mcp_servers.core.executor import Executor


def _write(writer: BinaryIO, answer: dict) -> None:
    writer.write(json.dumps(answer, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n")
    writer.flush()


def serve(executor: Executor, reader: BinaryIO, writer: BinaryIO, limit: int) -> None:
    """Answer messages from ``reader`` until it ends (the client closed stdin)."""
    while True:
        line = reader.readline(limit + 2)
        if not line:
            return
        if len(line) > limit and not line.endswith(b"\n"):
            while line and not line.endswith(b"\n"):  # drop the rest of the too-long line
                line = reader.readline(limit + 2)
            _write(writer, protocol.error(None, protocol.PARSE_ERROR, f"Thông điệp quá {limit} byte"))
            continue
        if not line.strip():
            continue
        try:
            message = protocol.parse(line)
        except (ValueError, UnicodeDecodeError):
            _write(writer, protocol.error(None, protocol.PARSE_ERROR, "JSON không hợp lệ"))
            continue
        answer = protocol.handle(message, executor)
        if answer is not None:
            _write(writer, answer)
