"""MCP servers of the app (tab MCP, docs/mcp_servers.md): a tool is a wrapper of one of the app's own HTTP endpoints,
described (name, description, input params) so that any agent can call it; a server groups tools and is served at
``http://127.0.0.1:8000/mcp/<server>`` over MCP's Streamable HTTP transport (JSON responses, no SSE).

- ``catalog``: the servers and tools, one folder per server in ``mcp_servers/`` (not in ``skills/``: a skill's
  SKILL.md only names the tool, ``mcp__<server>__<tool>``), their names, params and input schema;
- ``endpoints``: which of the app's routes a tool may wrap, and the request a call becomes;
- ``approvals``: calls of a write tool waiting for the student's «Cho phép một lần» on the MCP page;
- ``protocol``: the JSON-RPC methods of MCP (tools, resources, prompts);
- ``routes``: the management API (/v1/mcp/…) and the MCP endpoint (/mcp/<server>);
- ``skill_api`` / ``drafts`` / ``core_tools``: the skills' and the core's code as HTTP routes the tools wrap;
- ``client``: the app's own MCP client, for the agent loop (docs/mcp_plan.md M4);
- ``remote``: a Streamable HTTP client for MCP servers outside the app (``url:`` in server.yaml); ``remote_check``: which
  of them, their tools and the arguments of a call the app accepts;
- ``registry``: search in the public MCP Registry (agent/mcp_discovery.py).
"""
