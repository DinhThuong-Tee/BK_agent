"""The text of a Word, PDF, PowerPoint or Excel file of the student's work folder (``Skill.document_text``)."""
from __future__ import annotations

from app.core.skills.api import ToolRetry


def document_text(name: str, data: bytes) -> str:
    from fastapi import HTTPException

    from app.skill_runtime.study_projects.project_documents import extract_document  # reads PDF and Office: only when asked

    try:
        return extract_document(name, data)
    except HTTPException as failure:
        raise ToolRetry(f"Không đọc được «{name}»: {failure.detail}") from None
