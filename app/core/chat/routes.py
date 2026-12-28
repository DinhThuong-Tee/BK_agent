from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app import chat_store
from app.core import user_files
from app.core.agent import questions as agent_questions
from app.core.clock import now_local
from app.db.repositories import project_store
from app.core.http_guard import require_local_json, require_loopback_origin
from app.core.session_guard import session_guard
from app.skill_runtime.document_reader.attachments import read_attachment

router = APIRouter(prefix="/v1/chat", tags=["chat-tasks"])

PAGE_SIZE = 50
MAX_PAGE_SIZE = 200
NOT_HERE = "Không tìm thấy cuộc trò chuyện trong không gian này."


@router.get("/sessions")
def conversation_list(request: Request, project_id: UUID | None = None,
                      limit: int = Query(PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE), offset: int = Query(0, ge=0)):
    """One page of conversations, pinned first, then most recently active; ``next_offset`` asks for the next page (F126)."""
    require_loopback_origin(request)
    if project_id:
        project_store.require_project(str(project_id))
    # One row more than asked tells whether another page exists.
    rows = chat_store.conversations(limit=limit + 1, offset=offset,
                                    project_id=str(project_id) if project_id else None, standalone=not project_id)
    has_more = len(rows) > limit
    return {"sessions": rows[:limit], "has_more": has_more, "next_offset": offset + limit if has_more else None}


@router.get("/sessions/{session_id}/messages")
def conversation_messages(session_id: UUID, request: Request, project_id: UUID | None = None):
    require_loopback_origin(request)
    if project_store.project_for_session(str(session_id)) != (str(project_id) if project_id else None):
        raise HTTPException(404, NOT_HERE)
    # ``pending`` names the one draft that can still be confirmed, so the web client replays older Xác nhận/Hủy
    # cards as static history instead of offering buttons for drafts that are already done or replaced.
    state = chat_store.get_state(str(session_id))
    pending = state.get("pending") or {}
    current = {"draft_id": pending["id"], "expires_at": pending.get("expires_at")} if pending.get("id") else None
    # ``question`` names the one ask_user card still waiting and ``answered_questions`` the answers of the last ones
    # (app/core/agent/questions.py), so a reloaded page shows each card waiting or read only with its answer.
    # ``compaction``: the older messages folded into the conversation's summary (docs/memory.md §1), for the
    # «Đã tóm tắt ngữ cảnh» divider after message number ``folded``; None before the first compaction.
    return {"session_id": str(session_id), "messages": chat_store.transcript(str(session_id)), "pending": current,
            "compaction": chat_store.compaction(str(session_id)), **agent_questions.for_history(state, now_local())}


class ConversationLabel(BaseModel):
    """What the student changes on a conversation; a field left out stays, a blank title is the first question again."""
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, max_length=200)
    pinned: bool | None = None


@router.patch("/sessions/{session_id}")
def label_conversation(session_id: UUID, payload: ConversationLabel, request: Request, project_id: UUID | None = None):
    """Rename and/or pin one conversation. It changes the list only: no message, state or order of activity."""
    require_local_json(request)
    session = str(session_id)
    if project_store.project_for_session(session) != (str(project_id) if project_id else None):
        raise HTTPException(404, NOT_HERE)
    title = payload.title.replace("\x00", "") if payload.title is not None else None
    if not chat_store.label_conversation(session, title, payload.pinned):
        raise HTTPException(404, NOT_HERE)
    return {"saved": True, "session_id": session}


@router.delete("/sessions/{session_id}")
def delete_conversation(session_id: UUID, request: Request, project_id: UUID | None = None):
    """Delete one conversation: messages, task state, receipts and attachment text (F126).

    A project chat loses only its link to the project; the project and its documents stay. A conversation that is
    answering a request right now is refused (409), so the answer cannot write it back after the delete.
    """
    require_loopback_origin(request)
    session = str(session_id)
    project = str(project_id) if project_id else None
    if project_store.project_for_session(session) != project:
        raise HTTPException(404, NOT_HERE)
    with session_guard(session) as acquired:
        if not acquired:
            raise HTTPException(409, "Cuộc trò chuyện đang xử lý một yêu cầu. Hãy xóa sau khi có câu trả lời.")
        removed = chat_store.delete_conversation(session)
        user_files.forget(session)
        if project:
            project_store.forget_session(session)
    if not removed and not project:
        raise HTTPException(404, NOT_HERE)
    return {"deleted": True, "session_id": session}


@router.post("/attachments")
async def upload_image(request: Request, session_id: UUID, project_id: UUID | None = None):
    require_loopback_origin(request)
    return await read_attachment(request, session_id, project_id)
