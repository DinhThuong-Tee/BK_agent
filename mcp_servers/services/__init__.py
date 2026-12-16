"""The logic the MCP server's tools run, one package per domain (docs/mcp_server_plan.md). What each package
does; no code here.

- ``wayfinding``: places, walking graph, house-number addresses, directions text, route image, the next saved
  class (moved from skills/wayfinding/scripts/ on 2026-12-16; the app still imports it for its keyword route,
  show_directions, the walk between classes and the saved timetable).

A service is plain functions over data: no MCP, no HTTP, no print. Tools in ``mcp_servers/tools/`` call it.
"""
