"""Tool ``search_regulations`` (skill student-qa), ``runs: app``: the BM25 and vector indexes live in the app's memory
and GraphRAG runs from it, so the app searches (``POST /retrieval``, app/skill_runtime/student_qa/retrieval/api.py). Not
retried: a GraphRAG search calls a paid model.
"""
from __future__ import annotations

from mcp_servers.core.errors import ErrorCode, ToolError

UPSTREAM_TIMEOUT_S = 110  # BM25 and vectors take seconds, GraphRAG local about 20 s more, global up to 100 s; under timeout_s (120)
NOT_FOUND = "Kho văn bản quy chế không có đoạn nào khớp; đừng trả lời như thể quy chế có nói."


def run(arguments: dict, context) -> dict:
    answer = context.upstream.call("POST", "/retrieval", body={"query": arguments["query"]}, idempotent=False,
                                   timeout_s=UPSTREAM_TIMEOUT_S)
    if not isinstance(answer, dict) or not isinstance(answer.get("passages"), list):
        raise ToolError(ErrorCode.UPSTREAM_ERROR, "App BK-Agent trả lời không đúng dạng.")
    blocks = [f"[Nguồn: {item.get('source')} | {item.get('section')}"
              + (f" | Trang: {item['page']}" if item.get("page") else "") + f"]\n{item.get('text', '')}"
              for item in answer["passages"]]
    text = "\n\n".join(blocks) if answer.get("found") else NOT_FOUND
    return {**answer, "text": text}
