"""Tool ``ocr_image`` (skill document-reader), ``runs: local``. Same as the app's ``ocr_image``
(app/skill_runtime/document_reader/api_tools.py): only the local Tesseract reads the image
(``ocr.read_image_bytes(allow_remote=False)``, mcp_servers/services/document_reader/ocr.py), never a vision model, since the student agrees to that per upload
only. What the app refused (``ToolRetry``, an ``HTTPException`` of the OCR) is an error here with the same words.
"""
from __future__ import annotations

import base64
import binascii

from fastapi import HTTPException

from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.services.document_reader import ocr

MAX_BYTES = 5 * 1024 * 1024
CODES = {413: ErrorCode.INVALID_INPUT, 415: ErrorCode.INVALID_INPUT, 422: ErrorCode.INVALID_INPUT,
         428: ErrorCode.PERMISSION_DENIED, 503: ErrorCode.UPSTREAM_ERROR, 504: ErrorCode.TIMEOUT}
TYPED = "Nhờ sinh viên nhập nội dung ảnh bằng văn bản; không gọi lại với cùng ảnh."


def run(arguments: dict, context) -> dict:
    try:
        image = base64.b64decode(arguments["image_base64"], validate=True)
    except (binascii.Error, ValueError):
        raise ToolError(ErrorCode.INVALID_INPUT, "image_base64 không phải base64 hợp lệ.") from None
    if len(image) > MAX_BYTES:
        raise ToolError(ErrorCode.INVALID_INPUT, f"Ảnh tối đa {MAX_BYTES // (1024 * 1024)} MB.")
    try:
        text = ocr.read_image_bytes(image, allow_remote=False)
    except HTTPException as refused:
        code = CODES.get(refused.status_code, ErrorCode.UPSTREAM_ERROR)
        raise ToolError(code, str(refused.detail), TYPED if code is not ErrorCode.INVALID_INPUT else None) from None
    return {"found": bool(text.strip()), "text": text}
