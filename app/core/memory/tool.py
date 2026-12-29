"""The agent loop's ``memory`` and ``session_search`` tools (adapted from Hermes Agent ``tools/memory_tool.py`` and
``tools/session_search_tool.py``, MIT; docs/memory.md).

``memory`` writes the student's own computer only (``data/memories/``): nothing leaves the machine, so it needs no
approval card (the owner's rule covers calendar, classes, mail and Google writes; in a turn that reads an attached file
it waits on the «Bộ nhớ» page instead, ``store.turn_has_file``), and it is no step in the chat
either (owner, 2026-12-03; ``agent/runtime.py``): the student sees and undoes it on the «Bộ nhớ» page. The titles
below only name the tool's span in the trace. ``session_search`` reads the saved conversations (SQLite FTS5
over ``chat_messages``) and calls no model: it returns real messages.

Both are offered on the agent main path only (``agent/tools.py``); ``memory`` only while the memory is on.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app import chat_store
from app.core import google_data
from app.core.memory import context, store
from app.core.models import google_rule
from app.core.skills.api import ToolArguments as Arguments

MEMORY_DESCRIPTION = (
    "Lưu điều bền vững vào bộ nhớ dài hạn, còn đúng ở MỌI cuộc trò chuyện sau (bộ nhớ được đưa vào system prompt "
    "của các cuộc trò chuyện sau, nên mỗi mục phải ngắn và đáng giữ). Gom mọi thay đổi cho một target vào MỘT lần "
    "gọi: operations là danh sách {action: add|patch|remove, content?, old_text?}, áp dụng cùng lúc và giới hạn ký "
    "tự chỉ tính trên kết quả cuối, nên một lần gọi có thể vừa xóa/rút gọn mục cũ vừa thêm mục mới. "
    "target 'user' = sinh viên là ai (tên gọi, khóa, ngành, mục tiêu, cách muốn được trả lời); 'memory' = ghi chú của "
    "bạn (quy ước lâu dài khi làm việc với sinh viên này). Một điều chỉ ghi vào MỘT target. "
    "Chỉ lưu điều sinh viên nói rõ trong cuộc trò chuyện, hoặc khi sinh viên bảo nhớ ('nhớ giúp', 'từ giờ', 'luôn'); "
    "không suy đoán tính cách, trình độ hay sở thích; không biến một yêu cầu một lần thành sở thích lâu dài. "
    "Không lưu: tiến độ việc đang làm, lịch, điểm, nội dung tệp, câu trả lời quy chế, mật khẩu, mã OTP, token. "
    "patch: old_text là đoạn chép nguyên văn từ một mục, content là chữ thay vào; remove: old_text chọn mục cần xóa. "
    "Đầy thì lệnh add bị từ chối kèm các mục hiện có: gửi lại MỘT lô có cả remove/patch mục cũ và add. "
    "Sinh viên bảo quên điều gì thì remove mục đó. Kết quả báo đã lưu thì không gọi lại."
)

SEARCH_DESCRIPTION = (
    "Tìm trong các cuộc trò chuyện đã lưu (không gọi model, trả về tin nhắn thật). query = các từ cần tìm (dấu tiếng "
    "Việt không bắt buộc); thêm session_id để chỉ tìm trong một cuộc trò chuyện, hoặc chỉ session_id (bỏ query) để đọc "
    "lại cuộc trò chuyện đó. Dùng khi sinh viên nhắc lại điều đã bàn ở cuộc trò chuyện khác ('lần trước', 'hôm "
    "trước mình hỏi…'), hoặc cần chi tiết không có trong recent hay bộ nhớ."
)

READ_MESSAGES = 30
HIT_CHARS = 500


class MemoryOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["add", "patch", "remove"]
    content: str | None = Field(default=None, max_length=800)
    old_text: str | None = Field(default=None, max_length=800)


class MemoryArguments(Arguments):
    target: Literal["user", "memory"]
    operations: list[MemoryOperation] = Field(min_length=1, max_length=10)


class SessionSearchArguments(Arguments):
    query: str | None = Field(default=None, max_length=200)
    session_id: str | None = Field(default=None, max_length=80)
    limit: int = Field(default=8, ge=1, le=20)


def run_memory(args: MemoryArguments) -> dict:
    return store.apply(args.target, [op.model_dump(exclude_none=True) for op in args.operations],
                       hold=store.turn_has_file.get() or google_data.kind() == "read")


def _hit(found: dict) -> dict:
    text = found["text"]
    return {"session_id": found["session"], "conversation": found["title"], "role": found["role"],
            "text": text if len(text) <= HIT_CHARS else text[:HIT_CHARS].rstrip() + " …"}


def run_search(args: SessionSearchArguments) -> dict:
    current = context.turn_session.get()
    if args.session_id and not args.query:
        rows, _ = google_rule.visible(args.session_id, chat_store.messages_since(args.session_id, 0))
        if not rows:
            return {"mode": "read", "session_id": args.session_id, "found": False, "messages": []}
        shown = rows if len(rows) <= READ_MESSAGES else rows[:4] + rows[-(READ_MESSAGES - 4):]
        return {"mode": "read", "session_id": args.session_id, "found": True, "total_messages": len(rows),
                "messages": [{"role": role, "text": context._clip(text, HIT_CHARS)} for _, role, text in shown]}
    hits = []
    for found in chat_store.search_messages(args.query or "", args.session_id, args.limit):
        (row,), _ = google_rule.visible(found["session"], [(found["id"], found["role"], found["text"])])
        hits.append(_hit({**found, "text": row[2]}))
    return {"mode": "search", "query": args.query, "found": bool(hits), "results": hits,
            "note": "session_id trùng cuộc trò chuyện hiện tại là tin nhắn của chính cuộc này." if current else None}


def render_search(result: dict) -> str:
    if result.get("mode") == "read":
        if not result.get("found"):
            return "Không tìm thấy cuộc trò chuyện đó."
        lines = [f"- [{'Sinh viên' if item['role'] == 'user' else 'Trợ lý'}] {item['text']}" for item in result["messages"]]
        return "Nội dung cuộc trò chuyện đã lưu:\n" + "\n".join(lines)
    if not result.get("found"):
        return f"Không tìm thấy tin nhắn nào chứa «{result.get('query')}» trong các cuộc trò chuyện đã lưu."
    lines = [f"- «{item['conversation']}» [{'Sinh viên' if item['role'] == 'user' else 'Trợ lý'}]: {item['text']}"
             for item in result["results"]]
    return f"Tin nhắn đã lưu khớp «{result.get('query')}»:\n" + "\n".join(lines)


def memory_title(arguments: dict) -> str:
    adds = [str(op.get("content") or "") for op in arguments.get("operations") or [] if isinstance(op, dict)
            and op.get("action") == "add"]
    if adds:
        first = adds[0] if len(adds[0]) <= 60 else adds[0][:60].rstrip() + "…"
        return "Ghi nhớ: " + first + (f" (+{len(adds) - 1})" if len(adds) > 1 else "")
    return "Cập nhật bộ nhớ"


def memory_found(result: dict) -> str:
    if result.get("held"):
        return "Chờ sinh viên duyệt"
    if result.get("success"):
        return "Đã lưu · " + str(result.get("usage", ""))
    return "Chưa lưu: " + str(result.get("error", ""))[:120]


def search_title(arguments: dict) -> str:
    query = str(arguments.get("query") or "").strip()
    return f"Tìm trong các cuộc trò chuyện trước: “{query[:60]}”" if query else "Đọc lại một cuộc trò chuyện trước"


def search_found(result: dict) -> str:
    if result.get("mode") == "read":
        return f"{result.get('total_messages', 0)} tin nhắn" if result.get("found") else "Không tìm thấy"
    return f"{len(result.get('results') or [])} tin nhắn khớp"
