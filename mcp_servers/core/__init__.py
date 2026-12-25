"""The core of the MCP server ``mcp_servers``. What each module does; no code here.

- ``config``: the fixed address (127.0.0.1:8001), the app's (8000), size and time limits, folders.
- ``errors``: business error codes (INVALID_INPUT, NOT_FOUND, TIMEOUT, UPSTREAM_ERROR, PERMISSION_DENIED, INTERNAL)
  and ``ToolError`` with its ``hint``.
- ``logging``: JSON lines on stderr (``request_id``, ``tool_name``, ``duration_ms``, ``status``); never stdout.
- ``sandbox``: a path argument only inside the allowed folders, no ``..``, no symlink out of them.
- ``registry``: scans ``tools/*``, checks each ``tool.yaml``, imports its handler; strict (CI) or runtime (a bad tool
  is left out and listed by /readyz). Its ``data`` label decides what an agent outside the app gets of a tool.
- ``owner_data``: the student's stores are closed while an outside agent's handler runs.
- ``executor``: input check -> concurrency limit -> timeout -> handler -> output check -> error mapping; the counts
  /metrics shows.
- ``jobs``: long tools (``async_job``) run in the background, read at /jobs/{id}.
- ``upstream``: the HTTP client back to the BK-Agent app at 127.0.0.1:8000 (timeout, retry only when idempotent,
  circuit breaker).
- ``forward``: how a ``runs: app`` tool hands its work to the app: a read tool to ``/v1/tools/...``, a drafting tool
  to the app's ``/mcp/<server>`` (draft, «Cho phép một lần» on the app's MCP page, receipt).
- ``protocol``: MCP's JSON-RPC (initialize, ping, tools/list, tools/call) and the instructions built from the registry.
"""
