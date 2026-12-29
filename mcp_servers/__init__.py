"""The MCP server ``mcp_servers`` of BK-Agent: its own process on this computer (owner, 2026-12-16;
docs/mcp_server_plan.md; its port: ``core/config``). What each part does; no code here.

- ``server``: the HTTP app (POST /mcp over MCP, each tool's HTTP route, /healthz, /readyz, /metrics, /jobs/{id}) and
  its start with uvicorn.
- ``core/``: registry (scans ``tools/*``), executor (the one way a tool runs), protocol, errors, config, logging,
  path sandbox, long jobs, the client back to the app.
- ``api/``: the side HTTP endpoints, over the same executor.
- ``tools/<tool>/``: one self-contained folder per tool (``tool.yaml``, ``handler.py``, ``tests/``); ``_template/``
  is what ``scripts/new_tool.py`` copies.
- ``scripts/``: developer tools (new tool, skill <-> tool map, skill lint).
- ``tests/``: registry, executor, protocol and server tests.

The ``<server>/server.yaml`` + ``tools/*.yaml`` folders next to these are the MCP tab's catalogue in the app
(app/core/mcp/catalog.py, which skips any folder without server.yaml); they move to ``tools/<tool>/`` skill by skill.
"""
