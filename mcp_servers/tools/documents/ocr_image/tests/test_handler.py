"""Tool ocr_image (runs: local): characterization against the app's tool (app/skill_runtime/document_reader/api_tools.py),
the same reading for the same image, and its refusals as typed errors; never a vision model."""
from __future__ import annotations

import base64
from io import BytesIO
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from PIL import Image, ImageDraw, ImageFont

from app.core.skills.api import ToolRetry
from mcp_servers.core.config import Config
from mcp_servers.core.executor import Executor
from mcp_servers.core.registry import load
from mcp_servers.tools.documents.ocr_image import handler
from mcp_servers.services.document_reader import ocr
from app.skill_runtime.document_reader import api_tools


def png(text: str = "IT1110 Tin hoc dai cuong") -> str:
    image = Image.new("RGB", (900, 120), "white")
    ImageDraw.Draw(image).text((20, 30), text, fill="black", font=ImageFont.load_default(size=40))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


@pytest.fixture
def run():
    executor = Executor(load(Config()), Config())
    yield executor
    executor.close()


@pytest.mark.skipif(not ocr._tesseract(), reason="Tesseract is not on this machine")
def test_the_reading_equals_the_old_tool(run) -> None:
    image = png()
    outcome = run.call("ocr_image", {"image_base64": image})
    assert outcome.error is None and outcome.structured == api_tools.ocr_image(api_tools.Image(image_base64=image))
    assert outcome.structured["found"] is True and "Tin hoc dai cuong" in outcome.structured["text"]


def test_only_tesseract_reads_never_a_vision_model(run) -> None:
    with patch.object(ocr, "read_image_bytes", return_value="chữ") as read:
        assert run.call("ocr_image", {"image_base64": png()}).structured == {"found": True, "text": "chữ"}
    assert read.call_args.kwargs == {"allow_remote": False}


@pytest.mark.parametrize("arguments, words", [
    ({"image_base64": "không phải ảnh!!"}, "image_base64 không phải base64 hợp lệ."),
    ({"image_base64": base64.b64encode(b"x" * (5 * 1024 * 1024 + 1)).decode()}, "Ảnh tối đa 5 MB."),
])
def test_what_the_old_tool_refused_is_invalid_input_with_its_words(run, arguments, words) -> None:
    outcome = run.call("ocr_image", arguments)
    assert outcome.error.code.value == "INVALID_INPUT" and outcome.error.message == words
    with pytest.raises(ToolRetry, match=words):
        api_tools.ocr_image(api_tools.Image(**arguments))


@pytest.mark.parametrize("status, code", [(415, "INVALID_INPUT"), (428, "PERMISSION_DENIED"),
                                          (503, "UPSTREAM_ERROR"), (504, "TIMEOUT")])
def test_the_ocrs_refusals_are_typed_and_say_why(run, status, code) -> None:
    with patch.object(ocr, "read_image_bytes", side_effect=HTTPException(status, "Lý do của OCR.")):
        error = run.call("ocr_image", {"image_base64": png()}).error
    assert error.code.value == code and error.message == "Lý do của OCR."
    assert (error.hint == handler.TYPED) == (code != "INVALID_INPUT")


def test_an_image_of_5_mb_passes_the_size_checks(run) -> None:
    """Up to 5 MB, as the app's tool: past the server's usual 256 KB (S10)."""
    with patch.object(ocr, "read_image_bytes", return_value="") as read:
        outcome = run.call("ocr_image", {"image_base64": base64.b64encode(b"\x89PNG" + b"x" * (5 * 1024 * 1024 - 4)).decode()})
    assert outcome.structured == {"found": False, "text": ""} and read.called
