"""Tool ``draft_registration`` (skill academic-registration), ``runs: app``, ``approval: draft``. The app drafts
(checks the codes, the class table, clashes), waits for «Cho phép một lần» on its MCP page, then for each «Tiếp tục»
while the student signs in (and ticks reCAPTCHA) in its Chrome window (core/forward.py ``draft_tool``). Nothing is
registered here; the arguments go as given (the app fills its own defaults).
"""
from __future__ import annotations

from mcp_servers.core import forward

# The app's waits: approval 180 s, then up to 900 s for each «Tiếp tục» (approvals.CONTINUE_SECONDS). Its own cap
# for drafting tools (config.max_draft_timeout_s, owner 2026-12-16); just under timeout_s (3600).
UPSTREAM_TIMEOUT_S = 3590


def run(arguments: dict, context) -> dict:
    return forward.draft_tool(context, "academic_registration", "draft_registration", arguments, UPSTREAM_TIMEOUT_S)
