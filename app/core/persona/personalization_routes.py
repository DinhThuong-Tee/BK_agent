"""The «Cá nhân hóa» page's API (app/core/persona/personalization.py). Every write needs the app's own page."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.core.persona import personalization
from app.core.http_guard import require_local_json, require_loopback_origin

router = APIRouter(prefix="/v1/personalization", tags=["personalization"])
LIMITS = personalization.LIMITS


class Personalization(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(default="", max_length=LIMITS["name"])
    cohort: str = Field(default="", max_length=12)
    level: personalization.Level = ""
    about: str = Field(default="", max_length=LIMITS["about"])
    style: personalization.Style = "default"
    instructions: str = Field(default="", max_length=LIMITS["instructions"])


def _state(value: dict) -> dict:
    return {**value, "styles": personalization.STYLES, "levels": personalization.LEVELS, "limits": LIMITS}


@router.get("", dependencies=[Depends(require_loopback_origin)])
def get_personalization() -> dict:
    return _state(personalization.load())


@router.put("", dependencies=[Depends(require_local_json)])
def put_personalization(payload: Personalization) -> dict:
    if payload.cohort.strip() and not personalization.cohort_code(payload.cohort):
        raise HTTPException(422, "Khóa ghi theo dạng K68 (chữ K và hai chữ số).")
    return _state(personalization.save(payload.model_dump()))
