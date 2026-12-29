"""Calendar event contract, offline pipe grammar and OCR guards (the /v1/planner API was removed)."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

from mcp_servers.services.document_reader import ocr
from mcp_servers.services.personal_calendar.models import Lesson, parse_text


class EventModelTests(unittest.TestCase):
    lesson = {"title": "Toán cao cấp", "day": "2026-11-02", "start": "07:00", "end": "09:00", "room": "A101", "reminder_minutes": 15}

    def test_preview_reports_invalid_lines_without_guessing(self):
        payload = parse_text("02/11/2026 | 07:00 | 09:00 | Toán | A101\nThứ hai, tiết 1–3\n2026-11-03 | 09:00 | 07:00 | Sai")
        self.assertEqual(len(payload["events"]), 1)
        self.assertEqual(payload["events"][0]["day"], "2026-11-02")
        self.assertEqual(payload["events"][0]["room"], "A101")
        self.assertEqual([error["line"] for error in payload["errors"]], [2, 3])

    def test_invalid_inputs(self):
        for override in [{"end": "06:00"}, {"day": "2026-02-30"}, {"reminder_minutes": -1}, {"weekly_until": "2026-11-01"},
                         {"title": "   "}, {"start": "07:00:01"}, {"start": "07:00+00:00"}]:
            with self.subTest(override=override), self.assertRaises(ValidationError):
                Lesson.model_validate({**self.lesson, **override})

    def test_title_is_trimmed(self):
        self.assertEqual(Lesson.model_validate({**self.lesson, "title": "  Toán  "}).title, "Toán")


class OcrGuardTests(unittest.TestCase):
    def test_ocr_missing_dependency_has_actionable_error(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(ocr.shutil, "which", return_value=None), \
                patch.object(ocr, "PROGRAM", Path(temp)), self.assertRaises(HTTPException) as caught:
            ocr.read_image_bytes(b"\x89PNG\r\n\x1a\nplaceholder")
        self.assertEqual(caught.exception.status_code, 503)
        self.assertIn("Tesseract", caught.exception.detail)

    def test_ocr_rejects_bad_format_and_oversized_input(self):
        for payload, code in ((b"text", 415), (b"\x89PNG\r\n\x1a\n" + b"x" * (8 * 1024 * 1024), 413)):
            with self.subTest(code=code), self.assertRaises(HTTPException) as caught:
                ocr.read_image_bytes(payload)
            self.assertEqual(caught.exception.status_code, code)


if __name__ == "__main__":
    unittest.main()
