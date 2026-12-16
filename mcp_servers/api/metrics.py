"""GET /metrics: Prometheus text of the executor's counts (no arguments, no results, no student data)."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import PlainTextResponse

router = APIRouter()


@router.get("/metrics", response_class=PlainTextResponse)
def metrics(request: Request) -> str:
    calls, seconds = request.app.state.executor.metrics.snapshot()
    lines = ["# HELP mcp_tool_calls_total Tool calls by tool and status.", "# TYPE mcp_tool_calls_total counter"]
    lines += [f'mcp_tool_calls_total{{tool="{tool}",status="{status}"}} {count}'
              for (tool, status), count in sorted(calls.items())]
    lines += ["# HELP mcp_tool_seconds_total Time spent in tool calls.", "# TYPE mcp_tool_seconds_total counter"]
    lines += [f'mcp_tool_seconds_total{{tool="{tool}"}} {total:.3f}' for tool, total in sorted(seconds.items())]
    return "\n".join(lines) + "\n"
