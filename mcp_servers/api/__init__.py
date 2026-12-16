"""Side HTTP endpoints of the MCP server, over the same executor as MCP. What each module does; no code here.

- ``health``: GET /healthz (the process answers) and GET /readyz (tools loaded, tools left out and why, the state of
  the app on 8000 as the breaker sees it).
- ``metrics``: GET /metrics, Prometheus text: calls by tool and status, seconds by tool.
- ``jobs``: GET /jobs/{id}, the state and result of a long tool's job.
"""
