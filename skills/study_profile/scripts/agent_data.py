"""The agent loop's ``read_graph`` tool over the private study graph (Skill.agent_tools)."""
from __future__ import annotations

import re

from pydantic import Field

from app.core.progress import quoted
from app.core.skills.api import AgentTool, ToolArguments
from mcp_servers.services.study_profile import profile_query

COURSE_CODE = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{2,4})\s*-?\s*(\d{4}[A-Za-z]?)(?![A-Za-z0-9])")
NODE_LIMIT = 25  # nodes of one read handed to the model


def read_graph(query: str) -> dict:
    """The saved profile for the agent: only the course codes the query names, otherwise everything.

    The model wrote queries such as "điểm, tín chỉ, môn đã học" that no saved label contains, and read an empty
    profile (T-WF-10). Codes narrow the read; words do not, and codes that match nothing read everything too."""
    codes = list(dict.fromkeys((left + right).upper() for left, right in COURSE_CODE.findall(query or "")))
    if codes:
        nodes, edges = {}, []
        for code in codes:
            found = profile_query.query_local_graph(code)
            for node in found["nodes"]:
                nodes.setdefault(node["id"], node)
            edges += [edge for edge in found["edges"] if edge not in edges]
        nodes = list(nodes.values())
        if nodes:
            return {"nodes": nodes, "edges": edges}
    return profile_query.query_local_graph("")


class GraphQuery(ToolArguments):
    query: str = Field(default='', max_length=200)


def run(args: GraphQuery) -> dict:
    data = read_graph(args.query)
    return {'nodes': data['nodes'][:NODE_LIMIT], 'truncated': len(data['nodes']) > NODE_LIMIT}


def render(result: dict) -> str:
    clean = lambda value: str(value).replace('|', '\\|').replace('\n', ' ')
    return 'Dữ liệu đồ thị:\n' + '\n'.join('• ' + clean(item.get('label', '')) + ': ' + clean(item.get('data', {}))
                                          for item in result.get('nodes', []))


def title(arguments: dict) -> str:
    query = arguments.get('query')
    return 'Đọc hồ sơ học tập' + (': ' + quoted(str(query), 40) if query else '')


READ_GRAPH = AgentTool(
    name='read_graph',
    description=('Đọc môn học, tín chỉ, tiên quyết và dữ liệu cá nhân đã lưu. query rỗng = đọc toàn bộ; chỉ điền '
                 'mã môn (ví dụ "MI1114"), không điền chữ.'),
    arguments=GraphQuery,
    run=run,
    title=title,
    found=lambda result: f"{len(result.get('nodes', []))} mục",
    render=render,
)
