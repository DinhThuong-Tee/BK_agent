"""The «Cài đặt model» page's API (docs/model_settings.md; app/core/models/router.py).

Keys are written here and never read back: the page only learns whether a model has one and its last 4 characters.
Every write needs the app's own page (require_local_json).
"""
from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app import chat_store
from app.core.models import client as routed_client
from app.core.models import google_rule
from app.core.models import router as model_router
from app.core.models import machine, presets
from app.core.models import ollama as ollama_setup
from app.core.http_guard import require_local_json, require_loopback_origin

router = APIRouter(prefix="/v1/models", tags=["models"])
MODEL_ID = r"^[A-Za-z0-9._:/@~+-]{1,200}$"  # "~": OpenRouter's names for the latest model of a family
ModelType = Literal["llm", "embedding", "ocr"]


class Options(BaseModel):
    """Advanced options of one model; an empty field leaves the call site's own value."""
    model_config = ConfigDict(extra="forbid")
    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, gt=0, le=1)
    max_tokens: int | None = Field(default=None, ge=1, le=200_000)
    reasoning_effort: Literal["low", "medium", "high"] | None = None
    thinking: Literal["auto", "enabled", "disabled"] | None = None
    timeout_seconds: float | None = Field(default=None, ge=5, le=600)
    wait_for_quota: bool | None = None
    google_calendar: bool | None = None  # may be given Google Calendar data (models/google_rule.py)


def _item(item: model_router.Model) -> dict:
    return {"id": item.id, "type": item.type, "name": item.name, "model_id": item.model_id, "base_url": item.base_url,
            "enabled": item.enabled, "local": item.local, "has_key": bool(model_router.key_for(item)),
            "key_hint": model_router.key_hint(item), "options": item.options,
            "may_train": google_rule.may_train(item)}


def _state() -> dict:
    settings = model_router.load_settings()
    return {"active": model_router.active(), "models": [_item(item) for item in model_router.models(settings)],
            "default": settings["default"], "tasks": settings["tasks"], "task_labels": model_router.TASK_LABELS,
            "using": model_router.summary(settings),
            "ollama": {**model_router.ollama_state(refresh=True), "setup": ollama_setup.state(), "machine": machine.advice(machine.look())}}


def _known(model_id: str) -> None:
    try:
        model_router.get(model_id)
    except KeyError:
        raise HTTPException(404, "Không có model này.") from None


@router.get("/settings", dependencies=[Depends(require_loopback_origin)])
def get_settings() -> dict:
    return _state()


@router.get("/status", dependencies=[Depends(require_loopback_origin)])
def get_status() -> dict:
    """The chat page's hint when no model can answer yet. The app works without it."""
    return model_router.readiness()


class NewModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: ModelType = "llm"
    name: str = Field(default="", max_length=80)
    model_id: str = Field(pattern=MODEL_ID)
    base_url: str = Field(min_length=8, max_length=300)
    api_key: str | None = Field(default=None, max_length=500)
    options: Options | None = None


@router.post("/items", dependencies=[Depends(require_local_json)])
def add_model(payload: NewModel) -> dict:
    try:
        model_router.add_model(payload.type, payload.name, payload.model_id, payload.base_url,
                               (payload.api_key or "").strip() or None,
                               payload.options.model_dump(exclude_none=True) if payload.options else None)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return _state()


class ModelChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, max_length=80)
    model_id: str | None = Field(default=None, pattern=MODEL_ID)
    base_url: str | None = Field(default=None, max_length=300)
    api_key: str | None = Field(default=None, max_length=500)   # empty or missing: the saved key stays
    clear_key: bool = False
    enabled: bool | None = None
    options: Options | None = None


@router.post("/items/{model_id}", dependencies=[Depends(require_local_json)])
def change_model(model_id: str, payload: ModelChange) -> dict:
    _known(model_id)
    changes = payload.model_dump(exclude={"api_key", "clear_key", "options"}, exclude_none=True)
    if payload.options is not None:
        changes["options"] = payload.options.model_dump(exclude_none=True)
    try:
        model_router.update_model(model_id, changes, (payload.api_key or "").strip() or None, payload.clear_key)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return _state()


@router.post("/items/{model_id}/remove", dependencies=[Depends(require_local_json)])
def remove_model(model_id: str) -> dict:
    _known(model_id)
    model_router.remove_model(model_id)
    return _state()


class DefaultModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model_id: str


@router.post("/default", dependencies=[Depends(require_local_json)])
def set_default(payload: DefaultModel) -> dict:
    _known(payload.model_id)
    try:
        model_router.set_default(payload.model_id)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return _state()


class TaskModels(BaseModel):
    """A model id for a task, or null: the default model (OCR: none, the local Tesseract only)."""
    model_config = ConfigDict(extra="forbid")
    agent: str | None = None
    answer: str | None = None
    ocr: str | None = None


@router.post("/tasks", dependencies=[Depends(require_local_json)])
def set_tasks(payload: TaskModels) -> dict:
    try:
        model_router.set_tasks(payload.model_dump())
    except KeyError:
        raise HTTPException(404, "Không có model này.") from None
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return _state()


class TestRequest(BaseModel):
    """Either a saved model (``id``) or the modal's fields before saving."""
    model_config = ConfigDict(extra="forbid")
    id: str | None = None
    base_url: str | None = Field(default=None, max_length=300)
    api_key: str | None = Field(default=None, max_length=500)
    model_id: str | None = Field(default=None, max_length=200)


@router.post("/test", dependencies=[Depends(require_local_json)])
def test_model(payload: TestRequest) -> dict:
    """Kiểm tra kết nối: lists the endpoint's models with the key; no model is called."""
    saved = None
    if payload.id:
        _known(payload.id)
        saved = model_router.get(payload.id)
    base = payload.base_url or (saved.base_url if saved else None)
    if not base:
        raise HTTPException(422, "Cần Base URL.")
    key = (payload.api_key or "").strip() or (model_router.key_for(saved) if saved else None)
    return routed_client.test_endpoint(base, key, payload.model_id or (saved.model_id if saved else None))


# --- ready cards: the student only pastes a key (app/core/models/presets.py) -----------------------------------------

class PresetLink(BaseModel):
    text: str
    url: str


class PresetCard(BaseModel):
    id: str
    name: str
    free: bool
    recommended: bool
    price: str
    limits: str
    privacy: str
    steps: list[str]
    key_url: str
    links: list[PresetLink]
    key_hint: str | None  # the saved key's last characters; None: no key yet
    in_use: bool  # its model is the default one


@router.get("/presets", dependencies=[Depends(require_loopback_origin)])
def list_presets() -> list[PresetCard]:
    default = model_router.load_settings()["default"]
    cards = []
    for preset in presets.PRESETS:
        found = presets.saved(preset)
        cards.append(PresetCard(
            id=preset.id, name=preset.name, free=preset.free, recommended=preset.id == presets.RECOMMENDED, price=preset.price,
            limits=preset.limits, privacy=preset.privacy, steps=list(preset.steps), key_url=preset.key_url,
            links=[PresetLink(text=text, url=url) for text, url in preset.links],
            key_hint=model_router.key_hint(found) if found else None, in_use=bool(found) and found.id == default))
    return cards


class PresetKey(BaseModel):
    model_config = ConfigDict(extra="forbid")
    api_key: str = Field(min_length=8, max_length=500)


class PresetSaved(BaseModel):
    ready: bool  # False: the key is right and saved, but cannot answer yet (no money, the day's calls used up)
    message: str


@router.post("/presets/{preset_id}", dependencies=[Depends(require_local_json)])
def connect_preset(preset_id: str, payload: PresetKey) -> PresetSaved:
    """«Lưu và dùng»: the key is tried with one very short question, saved, and its model becomes the default."""
    try:
        preset = presets.get(preset_id)
    except KeyError:
        raise HTTPException(404, "Không có nhà cung cấp này.") from None
    try:
        item, problem = presets.connect(preset, payload.api_key.strip())
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return PresetSaved(ready=not problem, message=problem or f"{item.label} trả lời được ({item.model_id}) và là model mặc định.")


# --- Ollama, the built-in default (app/core/models/ollama.py) --------------------------------------------------------

@router.get("/ollama/setup", dependencies=[Depends(require_loopback_origin)])
def ollama_setup_progress() -> dict:
    """The install started at the first start (or by «Thử lại»): phase, message, percent."""
    return ollama_setup.state()


@router.post("/ollama/setup", dependencies=[Depends(require_local_json)])
def start_ollama_setup() -> dict:
    """«Thử lại» after a failed install, or «Cài Ollama» when the student removed it."""
    try:
        settings = model_router.load_settings()
        model = next((item.model_id for item in model_router.models(settings) if item.id == model_router.OLLAMA_ID), None)
        return ollama_setup.start(model)
    except ollama_setup.SetupFailed as error:
        raise HTTPException(409, str(error)) from None


# --- the chat's model picker -----------------------------------------------------------------------------------------

@router.get("/choices", dependencies=[Depends(require_loopback_origin)])
def model_choices(session_id: UUID | None = None) -> dict:
    """The LLMs that are on (the picker lists only these), what "Tự động" means now, and the conversation's choice
    (null: "Tự động", the settings page's models). The choice is saved by the next chat message (ChatRequest.model)."""
    settings = model_router.load_settings()
    models = [{"id": item.id, "label": item.label, "local": item.local}
              for item in model_router.models(settings) if item.type == "llm" and item.enabled]
    chosen = None
    if session_id is not None:
        saved = (chat_store.get_state(str(session_id)).get("model_choice") or {}).get("model")
        chosen = saved if any(item["id"] == saved for item in models) else None
    return {"active": model_router.active(), "models": models, "chosen": chosen,
            "auto": model_router.summary(settings)["answer"]}
