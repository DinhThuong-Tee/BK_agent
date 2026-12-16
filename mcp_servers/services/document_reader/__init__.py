"""Reading images. What each module does; no code here. Moved from app/skill_runtime/document_reader/ on 2026-12-16
(docs/mcp_server_plan.md, bước 4e); the uploads (attachments.py) stay in the app.

- ``ocr``: text from a PNG or JPEG with the local Tesseract; the optional vision model only after the student agreed for
  that upload. Moved as it was (owner, 2026-12-16): it still refuses with FastAPI's ``HTTPException``.
"""
