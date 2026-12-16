"""JSON log lines on stderr, one per event (docs/mcp_server_plan.md).

stdout is never written: a client that starts the server over stdio would read it as protocol. A tool call logs
``request_id``, ``tool_name``, ``duration_ms``, ``status`` and, on failure, ``error_code``; never the arguments or
the result (they may hold a student's data).
"""
from __future__ import annotations

import json
import logging
import sys
import time

LOGGER = "mcp_servers"
FIELDS = ("request_id", "tool_name", "duration_ms", "status", "error_code")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(record.created)),
                "level": record.levelname, "logger": record.name, "message": record.getMessage()}
        for field in FIELDS:
            if hasattr(record, field):
                line[field] = getattr(record, field)
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        return json.dumps(line, ensure_ascii=False)


def setup(level: int = logging.INFO) -> None:
    """Every log of the process (ours, uvicorn's) as JSON on stderr. Called once by server.main."""
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)


def get(name: str = "") -> logging.Logger:
    return logging.getLogger(f"{LOGGER}.{name}" if name else LOGGER)


def call_done(log: logging.Logger, *, request_id: str, tool_name: str, duration_ms: float, status: str,
              error_code: str | None = None) -> None:
    extra = {"request_id": request_id, "tool_name": tool_name, "duration_ms": round(duration_ms, 1), "status": status}
    if error_code:
        extra["error_code"] = error_code
    log.info("tool call", extra=extra)
