"""The OCR as an API / MCP tool (``Skill.api_tools``; tools of mcp_servers in mcp_servers/tools/, docs/mcp_plan.md M1, Q4).

Deprecated: the server mcp_servers has ``ocr_image`` (mcp_servers/tools/documents/ocr_image/, bước 4e of
docs/mcp_server_plan.md), the same reading; this stays until the agent loop calls that server (4h).

Only the local Tesseract reads the image (``ocr.read_image_bytes(allow_remote=False)``): an image sent through MCP is
never handed to a vision model, whatever the settings say, since the student agreed to that per upload only. PNG or
JPEG, sent as base64, at most ``MAX_BYTES``. Nothing is stored.
"""
from __future__ import annotations

import base64
import binascii

from pydantic import Field

from app.core.skills.api import AgentTool, ToolArguments, ToolRetry
from mcp_servers.services.document_reader import ocr

MAX_BYTES = 5 * 1024 * 1024


class Image(ToolArguments):
    image_base64: str = Field(min_length=8, max_length=MAX_BYTES * 4 // 3 + 8, description="Ảnh PNG hoặc JPEG, mã base64")


def ocr_image(args: Image) -> dict:
    try:
        image = base64.b64decode(args.image_base64, validate=True)
    except (binascii.Error, ValueError):
        raise ToolRetry("image_base64 không phải base64 hợp lệ.") from None
    if len(image) > MAX_BYTES:
        raise ToolRetry(f"Ảnh tối đa {MAX_BYTES // (1024 * 1024)} MB.")
    text = ocr.read_image_bytes(image, allow_remote=False)
    return {"found": bool(text.strip()), "text": text}


OCR_IMAGE = AgentTool(
    name="ocr_image",
    description=("Đọc chữ trong ảnh (thời khóa biểu, bảng lớp, giấy tờ) bằng Tesseract trên máy; không gửi ảnh ra "
                 "ngoài. Ảnh PNG/JPEG mã base64, tối đa 5 MB."),
    arguments=Image, run=ocr_image, title=lambda _: "Đọc chữ trong ảnh", render=lambda result: result.get("text", ""))
