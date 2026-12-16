"""The study projects' document search as an API / MCP tool (``Skill.api_tools``; tools of mcp_servers in mcp_servers/tools/,
docs/mcp_plan.md M1). Read only: the passages of a project's own documents that match a question, ranked as the
project chat ranks them (``project_documents.relevant_chunks``, BM25). Listing projects and documents is the existing
GET /v1/projects API, wrapped by YAML only.

Deprecated: the server mcp_servers has the same four tools (mcp_servers/tools/, bước 4e of docs/mcp_server_plan.md),
which call this route; it stays until the agent loop calls that server (4h).
"""
from __future__ import annotations

from pydantic import Field

from app.core.skills.api import AgentTool, ToolArguments, ToolRetry
from app.db.repositories import project_store
from app.skill_runtime.study_projects import project_documents

CHUNK_CHARS = 1_600


class Search(ToolArguments):
    project_id: str = Field(min_length=1, max_length=64, description="id của dự án (từ list_projects)")
    question: str = Field(min_length=1, max_length=500, description="Câu hỏi hoặc từ khóa")
    limit: int = Field(5, ge=1, le=10, description="Số đoạn trả về")


def search_project_documents(args: Search) -> dict:
    try:
        project_store.require_project(args.project_id)
    except Exception:  # noqa: BLE001 - an HTTPException(404) of the store: say it to the caller as a refusal
        raise ToolRetry(f"Không có dự án {args.project_id}; gọi list_projects để lấy id.") from None
    found = project_documents.relevant_chunks(args.project_id, args.question, args.limit)
    passages = [{"file": filename, "section": section, "text": text[:CHUNK_CHARS]} for _, filename, section, text in found]
    text = "\n\n".join(f"[{item['file']} · {item['section']}]\n{item['text']}" for item in passages)
    return {"found": bool(passages), "passages": passages, "text": text or "Tài liệu của dự án không có đoạn nào khớp."}


SEARCH_PROJECT_DOCUMENTS = AgentTool(
    name="search_project_documents",
    description=("Tìm trong tài liệu đã tải lên của một dự án học tập (PDF, Word, slide): trả các đoạn khớp câu hỏi kèm "
                 "tên tệp và trang/slide. Chỉ đọc."),
    arguments=Search, run=search_project_documents, title=lambda _: "Tìm trong tài liệu dự án",
    render=lambda result: result.get("text", ""))
