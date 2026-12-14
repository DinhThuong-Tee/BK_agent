"""Minimal Langfuse observations without prompts, outputs or attachment data."""
from __future__ import annotations

import logging
import os
import re

from app.core.settings import settings

logger = logging.getLogger(__name__)


# Only these generic regulation words may leave the machine. All other tokens,
# including names, IDs, addresses and passwords, become a fixed placeholder.
SAFE_QUESTION_WORDS = frozenset("""
ai ban bao bao_luu bieu bieu_mau cho co cong_no cua cach can cac diem dieu
dieu_kien don duoc gi giay gio han hoc hoc_phi ho_so khi khoa ky la lam le
lien_he muc nao ngay nghia nghi nop o phuc_tra phuc_khao quy quy_che sinh
sinh_vien sau so tai thac_mac theo thi thoi thu_tuc tin truoc truong trong
ve voi xac_nhan xin yeu_cau
""".split()) | frozenset("""
ai bạn bao bảo biểu cho có còn công của cách cần các điểm điều đơn được gì
giấy giờ hạn học hồ khi khoa kỳ là làm lệ liên mục nào ngày nghĩa nghỉ nộp
ở phúc quy sinh sau số tại thắc theo thì thời thủ tin trước trường trong về
với xác xin yêu
""".split())

ALLOWED_TOOLS = frozenset({"search_regulations", "read_file"})


def redact_regulation_question(question: str) -> str:
    """Return only allowlisted words; unknown tokens never reach the trace."""
    words = re.findall(r"\w+", question.casefold(), flags=re.UNICODE)[:40]
    redacted = []
    for word in words:
        safe = word if word in SAFE_QUESTION_WORDS else "[ẩn]"
        if safe != "[ẩn]" or not redacted or redacted[-1] != "[ẩn]":
            redacted.append(safe)
    return " ".join(redacted) or "[ẩn]"


def record_regulations_trace(question: str, mode: str, messages: list,
                             latency_ms: float, model: str) -> None:
    """Record metadata after the turn; no automatic LangChain callback is used."""
    if not settings.langfuse_enabled or not os.getenv("LANGFUSE_PUBLIC_KEY") or not os.getenv("LANGFUSE_SECRET_KEY"):
        return
    tool_names = []
    input_tokens = output_tokens = 0
    for message in messages:
        for call in getattr(message, "tool_calls", ()) or ():
            name = call.get("name") if isinstance(call, dict) else None
            tool_names.append(name if name in ALLOWED_TOOLS else "other_tool")
        usage = getattr(message, "usage_metadata", None) or {}
        input_tokens += int(usage.get("input_tokens") or 0)
        output_tokens += int(usage.get("output_tokens") or 0)
    try:
        from langfuse import get_client
    except ImportError:  # an old .venv without langfuse: say so instead of going quiet (review F146)
        logger.warning("LANGFUSE_ENABLED is set but the langfuse package is missing; run pip install -r requirements.txt")
        return
    try:
        client = get_client()
        with client.start_as_current_observation(
            as_type="span", name="regulations-turn",
            input={"question": redact_regulation_question(question)},
            metadata={"mode": mode, "latency_ms": round(latency_ms, 2),
                      "tool_calls": len(tool_names)},
        ):
            for name in tool_names:
                with client.start_as_current_observation(as_type="tool", name=name):
                    pass
            if input_tokens or output_tokens:
                with client.start_as_current_observation(
                    as_type="generation", name="regulations-model", model=model,
                ) as generation:
                    generation.update(usage_details={"input": input_tokens, "output": output_tokens})
    except Exception:
        # Telemetry must never interrupt a user request or leak exception text.
        return
