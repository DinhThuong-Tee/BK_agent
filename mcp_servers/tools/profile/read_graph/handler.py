"""Tool ``read_graph`` (skill study-profile). Same result as the app's ``read_graph``
(app/skill_runtime/study_profile/agent_data.py: ``run`` and its ``render`` as the text): only the course codes the query
names, otherwise the whole profile, at most ``NODE_LIMIT`` nodes. The graph is read with profile_query.
"""
from __future__ import annotations

import re

from mcp_servers.services.study_profile import profile_query

COURSE_CODE = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{2,4})\s*-?\s*(\d{4}[A-Za-z]?)(?![A-Za-z0-9])")
NODE_LIMIT = 25


def _read(query: str) -> dict:
    """Codes narrow the read; words do not, and codes that match nothing read everything too (T-WF-10)."""
    codes = list(dict.fromkeys((left + right).upper() for left, right in COURSE_CODE.findall(query or "")))
    if codes:
        nodes, edges = {}, []
        for code in codes:
            found = profile_query.query_local_graph(code)
            for node in found["nodes"]:
                nodes.setdefault(node["id"], node)
            edges += [edge for edge in found["edges"] if edge not in edges]
        if nodes:
            return {"nodes": list(nodes.values()), "edges": edges}
    return profile_query.query_local_graph("")


def _text(nodes: list[dict]) -> str:
    clean = lambda value: str(value).replace("|", "\\|").replace("\n", " ")  # noqa: E731
    return "Dữ liệu đồ thị:\n" + "\n".join("• " + clean(item.get("label", "")) + ": " + clean(item.get("data", {}))
                                          for item in nodes)


def run(arguments: dict, context) -> dict:
    nodes = _read(arguments.get("query", ""))["nodes"]
    shown = nodes[:NODE_LIMIT]
    return {"nodes": shown, "truncated": len(nodes) > NODE_LIMIT, "text": _text(shown)}
