"""PLANNED, NOT USED: no runtime code builds or reads SkillMetadata/SkillPermission (only tests/structure/test_contracts.py).

Its fields are a draft and do not match the stored data; skills are declared by app/core/skills/api.py Skill and user skills by custom_skills SkillManifest.
Do not take it as the schema of record (review F141).
"""
from __future__ import annotations

from enum import StrEnum

from pydantic import Field

from app.contracts.base import ContractModel


class SkillPermission(StrEnum):
    REGULATIONS_READ = "regulations:read"
    MEMORY_READ = "memory:read"
    MEMORY_WRITE = "memory:write"
    SCHEDULE_READ = "schedule:read"
    SCHEDULE_WRITE = "schedule:write"
    TELEGRAM_SEND = "telegram:send"
    GOOGLE_CALENDAR = "google-calendar:write"
    MAIL_SEND = "mail:send"
    GRADES_READ = "grades:read"


class SkillMetadata(ContractModel):
    id: str = Field(min_length=3, max_length=80, pattern=r"^[a-z][a-z0-9-]*$")
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=1000)
    activation: list[str] = Field(default_factory=list, max_length=30)
    permissions: list[SkillPermission] = Field(default_factory=list, max_length=20)
    publisher: str = Field(min_length=1, max_length=120)
    content_hash: str = Field(min_length=32, max_length=128)
    enabled: bool = False
