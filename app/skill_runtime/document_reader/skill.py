"""Declaration of the built-in skill `document-reader` (see app/core/skills/api.py)."""
from app.core.skills.api import Skill
from app.skill_runtime.document_reader.api_tools import OCR_IMAGE
from app.skill_runtime.document_reader.file_text import document_text

SKILL = Skill(
    id='document-reader',
    handler='attachment-pipeline',
    version='1.0.0',
    requires=('study-projects',),
    document_text=document_text,
    api_tools=(OCR_IMAGE,),  # tools of mcp_servers (mcp_servers/tools/)
)
