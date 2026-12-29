"""The models on the «Cài đặt model» page (owner, 2026-11-30; docs/model_settings.md).

A model is one OpenAI-compatible endpoint (``base_url``), the id sent to it (``model_id``), a display name, an optional
key, a type and an on/off switch:

- ``llm``: answers and reasons (chat completions);
- ``embedding``: kept in the list for a later index built with it; retrieval still uses the local E5 model its index
  was built with (a query vector must come from the same model as the passages' vectors);
- ``ocr``: reads an uploaded image (chat completions with an image).

One LLM is the **default model**. Each task may name its own model, otherwise it uses the default:

- ``agent``: understanding a message, the agent loop, the skill router, user skills, project answers;
- ``answer``: the regulations answer;
- ``ocr``: reading an image; only an ``ocr`` model, and none means the local Tesseract only.

A call that fails for a passing reason (429, timeout, network, 5xx, an empty reply) is made once more on the same model
(``client.RoutedClient``; owner, 2026-12-19); another model is never tried (owner, 2026-12-02). ``/model`` can put one model first for a conversation (``session_choice``).

Advanced options per model (``options``): temperature, top_p, max_tokens, reasoning_effort, thinking, timeout. A set
value replaces what the call site asked for; ``thinking`` "auto" keeps the old rule (DeepSeek models get
``thinking: disabled``). ``wait_for_quota`` is about the retry: a model with few free calls a minute makes the student wait
for the next minute's instead of failing the turn (the free cards of ``presets`` set it).

Ollama on this computer is offered, never installed by itself (chủ dự án, 2026-12-09): a fresh install has no model,
and the chat asks the student to add a model with a key or to press «Tải về Ollama» in Cài đặt model. That download
(app/core/models/ollama.py) adds the ``ollama`` model and makes it the default when there is none
(``use_ollama_model``). The ``ollama`` entry can be turned off but stays the one the setup fills in.

Storage: data/model-settings.json (version 2), keys in data/model-keys.bin (DPAPI, ``local_secrets``) by model id,
never returned by the API (only "…1234"). The version-1 file (sources, order, sign-ins) is converted once on load.
"""
from __future__ import annotations

import json
import logging
import os
import re
import secrets
import threading
import time
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path

from app.core import local_secrets, progress
from app.core.paths import HOME

logger = logging.getLogger(__name__)
SETTINGS_FILE = HOME / "data" / "model-settings.json"
KEYS_FILE = HOME / "data" / "model-keys.bin"
AUTO = "auto"
VERSION = 2
TYPES = ("llm", "embedding", "ocr")
TYPE_LABELS = {"llm": "LLM", "embedding": "Embedding", "ocr": "OCR"}
TASKS = ("agent", "answer", "ocr")
TASK_LABELS = {"agent": "Agent: phân tích yêu cầu, tác vụ, dự án",
               "answer": "Trả lời câu hỏi quy chế",
               "ocr": "Đọc ảnh (OCR)"}
TASK_TYPE = {"agent": "llm", "answer": "llm", "ocr": "ocr"}
OPTION_KEYS = ("temperature", "top_p", "max_tokens", "reasoning_effort", "thinking", "timeout_seconds", "wait_for_quota",
               "google_calendar")  # the last: the plan does not train on what it gets (models/google_rule.py)
DEFAULT_TIMEOUT = 60.0
NO_MODEL = ("Chưa có model nào dùng được nên mình đã dừng và chưa thực hiện gì cho yêu cầu này. "
            "Mở [Cài đặt model](/settings/models) để thêm hoặc bật một model và chọn làm mặc định.")
CUSTOM_PREFIX = "m-"
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
# The built-in default: Ollama on this computer.
OLLAMA_ID = "ollama"
OLLAMA_OCR_ID = "ollama-ocr"
OLLAMA_NAME = "Ollama"
OLD_OLLAMA_NAMES = {"Ollama trên máy"}  # renamed 2026-11-30 (owner): just "Ollama"
DEFAULT_OLLAMA_BASE = "http://127.0.0.1:11434/v1"
DEFAULT_OLLAMA_MODEL = "qwen2.5:7b"


def _ollama_base_from_env() -> str:
    """OLLAMA_BASE_URL in .env, only on this computer (the app installs, starts and pulls into the local Ollama);
    anything else is ignored with a warning and the default is used."""
    from urllib.parse import urlsplit

    text = os.getenv("OLLAMA_BASE_URL", "").strip().rstrip("/")
    if not text:
        return DEFAULT_OLLAMA_BASE
    try:
        parts = urlsplit(text)
        ok = parts.scheme in {"http", "https"} and (parts.hostname or "") in LOOPBACK_HOSTS and parts.port is not None
    except ValueError:
        ok = False
    if not ok:
        logger.warning("OLLAMA_BASE_URL=%r is not http://127.0.0.1:<port>/v1; using %s", text, DEFAULT_OLLAMA_BASE)
        return DEFAULT_OLLAMA_BASE
    return text if text.endswith("/v1") else text + "/v1"


OLLAMA_BASE = _ollama_base_from_env()
OLLAMA_MODEL = os.getenv("OLLAMA_DEFAULT_MODEL", "").strip() or DEFAULT_OLLAMA_MODEL
# Ollama lives in the app's own folder (chủ dự án, 2026-12-09): the standalone build (ollama.exe and lib/, no window, no
# tray, no Start menu entry) in data/ollama, its models in data/ollama/models. Only this copy counts as installed; the
# app starts it and it ends with the app (app/core/models/ollama.py).
OLLAMA_HOME = HOME / "data" / "ollama"
OLLAMA_MODELS = OLLAMA_HOME / "models"
OLLAMA_EXE = (Path(os.environ["OLLAMA_EXE"].strip().strip('"')) if os.getenv("OLLAMA_EXE", "").strip()
              else OLLAMA_HOME / "ollama.exe")
OLLAMA_CACHE_SECONDS = 30

# /model for the conversation that is running: {"model": id}; set by chat_api per request.
session_choice: ContextVar[dict | None] = ContextVar("model_session_choice", default=None)
_lock = threading.RLock()


class ModelFailed(progress.Stopped):
    """The model of a task failed or there is none: the turn stops here and the chat says why (owner, 2026-12-02).

    A ``progress.Stopped``, so it passes every ``except Exception`` that used to fall back (another model, quoted
    passages, keyword rules), the agent loop puts the chat state back (keeping a run's finished reads for
    "tiếp tục"), and nothing after it runs. ``chat_api.one_turn`` turns it into the answer of the turn. ``message`` is
    Vietnamese and names the model and the reason."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class Quota:
    """What a 429 says: ``wait`` seconds until the next call may pass (None: it does not say), ``day``: the day's calls are
    used up, ``none``: this key has no free call of this model at all."""
    words: str
    wait: float | None = None
    day: bool = False
    none: bool = False


def quota(error: BaseException) -> Quota:
    """A 429 in the words of Gemini (the error's details), of OpenRouter (its message, X-RateLimit-Reset) or with a plain
    Retry-After."""
    response = getattr(error, "response", None)
    try:
        text, headers = response.text, response.headers
    except Exception:  # noqa: BLE001 - an error made without a response, or one whose body was not read
        text, headers = "", {}
    text = f"{text} {error}"
    if re.search(r"limit:\s*0\b", text):
        return Quota("gói miễn phí của key này không có lượt nào cho model này", none=True)
    wait = None
    told = re.search(r'retry(?:Delay"?\s*:\s*"?| (?:in|after) )([\d.]+)\s*s', text, re.IGNORECASE)
    try:
        if headers.get("retry-after"):
            wait = float(headers["retry-after"])
        elif told:
            wait = float(told[1])
        elif headers.get("x-ratelimit-reset"):  # milliseconds since 1970
            wait = max(0.0, float(headers["x-ratelimit-reset"]) / 1000 - time.time())
    except ValueError:
        pass  # a date, or not a number
    if re.search(r"per.?day|daily", text, re.IGNORECASE):
        return Quota("đã hết lượt gọi của hôm nay (429); đợi hôm sau hoặc dùng model khác", wait, day=True)
    return Quota("hết lượt hoặc vượt giới hạn gọi (429)", wait)


def failure_reason(error: BaseException) -> str:
    """Why a call failed, in the student's words: quota, timeout, refused key, unknown model id, status."""
    import openai

    status = getattr(error, "status_code", None)
    if isinstance(error, openai.RateLimitError):
        return quota(error).words
    if isinstance(error, openai.APITimeoutError):
        return "quá thời gian chờ"
    if isinstance(error, openai.APIConnectionError):
        return "không kết nối được tới máy chủ của model"
    if isinstance(error, (openai.AuthenticationError, openai.PermissionDeniedError)):
        return f"API key bị từ chối ({status})"
    if isinstance(error, openai.NotFoundError):
        return "máy chủ không có model ID này (404)"
    if status == 402:
        return "hết tiền hoặc hết hạn mức (402)"
    if status:
        return f"máy chủ trả mã lỗi {status}"
    return f"lỗi {type(error).__name__}"


def failed_message(item: "Model", reason: str) -> str:
    name = item.label if item.label == item.model_id else f"{item.label} ({item.model_id})"
    return (f"Model {name} gặp lỗi: {reason}. Mình đã dừng và chưa thực hiện gì cho yêu cầu này. "
            "Bạn hãy thử lại sau, hoặc đổi model trong [Cài đặt model](/settings/models).")


@dataclass(frozen=True)
class Model:
    id: str
    type: str
    name: str
    model_id: str
    base_url: str
    enabled: bool = True
    options: dict = field(default_factory=dict)

    @property
    def label(self) -> str:
        """The display name (owner, 2026-11-30: "Ollama", not "Ollama trên máy · hf.co/…"); the model id is shown
        beside it on the settings page."""
        return self.name or self.model_id

    @property
    def local(self) -> bool:
        from urllib.parse import urlsplit
        return (urlsplit(self.base_url).hostname or "").lower() in LOOPBACK_HOSTS


# --- developer switch ----------------------------------------------------------------------------------------------

DEV_SWITCH = "MODEL_SOURCE"


def dev_env_mode() -> bool:
    """Developers only (owner, 2026-11-27): ``MODEL_SOURCE=env`` in .env makes the app use the endpoints and keys in
    .env (DEEPSEEK_*, INTENT_*, ADVISORY_*) instead of the models on the settings page, for tests and evals."""
    return os.getenv(DEV_SWITCH, "").strip().lower() == "env"


def active() -> bool:
    """The models on the settings page answer, unless a developer set MODEL_SOURCE=env."""
    return not dev_env_mode()


# --- settings ------------------------------------------------------------------------------------------------------

def check_base_url(url: str) -> str:
    """An OpenAI-compatible base address: https, or http to this computer; no login, query or fragment in it."""
    from urllib.parse import urlsplit

    text = (url or "").strip().rstrip("/")
    try:
        parts = urlsplit(text)
        host = (parts.hostname or "").lower()
    except ValueError:
        raise ValueError("Địa chỉ API không hợp lệ.") from None
    if parts.username or parts.password or parts.query or parts.fragment or not host or len(text) > 300:
        raise ValueError("Base URL phải có dạng https://tên-miền/v1, không kèm tài khoản hay tham số.")
    if parts.scheme == "https" or (parts.scheme == "http" and host in LOOPBACK_HOSTS):
        return text
    raise ValueError("Chỉ nhận địa chỉ https:// (hoặc http:// tới chính máy này) để key không bị gửi đi dạng chữ thường.")


def clean_options(value: dict | None) -> dict:
    """Only the known options, without empty values."""
    return {key: item for key, item in (value or {}).items() if key in OPTION_KEYS and item not in (None, "")}


def _model(item: dict) -> Model | None:
    try:
        model = Model(id=str(item["id"]), type=str(item["type"]), name=str(item["name"]).strip()[:80],
                      model_id=str(item["model_id"]).strip()[:200], base_url=check_base_url(str(item["base_url"])),
                      enabled=bool(item.get("enabled", True)), options=clean_options(item.get("options")))
    except (KeyError, TypeError, ValueError):
        return None
    return model if model.type in TYPES and model.name and model.model_id else None


def _empty() -> dict:
    return {"version": VERSION, "models": [], "default": None, "tasks": {task: None for task in TASKS}}


def load_settings() -> dict:
    with _lock:
        try:
            value = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return _empty()
        if not isinstance(value, dict):
            return _empty()
        if value.get("version") != VERSION:
            value = _migrate(value)
            save_settings(value)
    value["models"] = [item for item in value.get("models", []) if isinstance(item, dict) and _model(item)]
    renamed = [item for item in value["models"] if item["id"] in (OLLAMA_ID, OLLAMA_OCR_ID) and item["name"] in OLD_OLLAMA_NAMES]
    for item in renamed:
        item["name"] = OLLAMA_NAME
    if renamed:
        save_settings(value)
    known = {item["id"] for item in value["models"]}
    value["default"] = value.get("default") if value.get("default") in known else None
    tasks = value.get("tasks") if isinstance(value.get("tasks"), dict) else {}
    value["tasks"] = {task: tasks.get(task) if tasks.get(task) in known else None for task in TASKS}
    return value


def save_settings(value: dict) -> None:
    with _lock:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        temporary = SETTINGS_FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(SETTINGS_FILE)


def models(settings: dict | None = None) -> list[Model]:
    return [found for found in (_model(item) for item in (settings or load_settings())["models"]) if found]


def get(model_id: str, settings: dict | None = None) -> Model:
    for item in models(settings):
        if item.id == model_id:
            return item
    raise KeyError(model_id)


def add_model(type: str, name: str, model_id: str, base_url: str, api_key: str | None = None,
              options: dict | None = None, enabled: bool = True) -> Model:
    if type not in TYPES:
        raise ValueError("Loại model phải là LLM, Embedding hoặc OCR.")
    item = {"id": CUSTOM_PREFIX + secrets.token_hex(4), "type": type, "name": (name or model_id).strip()[:80],
            "model_id": model_id.strip(), "base_url": check_base_url(base_url), "enabled": enabled,
            "options": clean_options(options)}
    if not item["model_id"]:
        raise ValueError("Cần Model ID (tên model gửi tới API, ví dụ gpt-4o-mini).")
    with _lock:
        settings = load_settings()
        settings["models"].append(item)
        if type == "llm" and enabled and not settings["default"]:
            settings["default"] = item["id"]  # the first LLM becomes the default, so the chat answers at once
        save_settings(settings)
    if api_key:
        set_key(item["id"], api_key)
    return _model(item)


def update_model(model_id: str, changes: dict, api_key: str | None = None, clear_key: bool = False) -> Model:
    with _lock:
        settings = load_settings()
        item = next((entry for entry in settings["models"] if entry["id"] == model_id), None)
        if item is None:
            raise KeyError(model_id)
        for key in ("name", "model_id"):
            if changes.get(key) is not None:
                text = str(changes[key]).strip()
                if not text:
                    raise ValueError("Tên và Model ID không được để trống.")
                item[key] = text[:200]
        address = item["base_url"]
        if changes.get("base_url") is not None:
            item["base_url"] = check_base_url(changes["base_url"])
        if changes.get("enabled") is not None:
            item["enabled"] = bool(changes["enabled"])
            if not item["enabled"]:
                _forget(settings, model_id)
        if changes.get("options") is not None:
            item["options"] = clean_options(changes["options"])
        elif api_key or clear_key or item["base_url"] != address:
            item["options"] = {key: value for key, value in (item.get("options") or {}).items() if key != "google_calendar"}
        if item["type"] == "llm" and item["enabled"] and not settings["default"]:
            settings["default"] = item["id"]
        save_settings(settings)
    if clear_key:
        set_key(model_id, None)
    elif api_key:
        set_key(model_id, api_key)
    return _model(item)


def _forget(settings: dict, model_id: str) -> None:
    """A model turned off or removed stops being the default or a task's model."""
    if settings["default"] == model_id:
        settings["default"] = next((entry["id"] for entry in settings["models"]
                                    if entry["type"] == "llm" and entry.get("enabled", True) and entry["id"] != model_id), None)
    settings["tasks"] = {task: (None if chosen == model_id else chosen) for task, chosen in settings["tasks"].items()}


def remove_model(model_id: str) -> None:
    with _lock:
        settings = load_settings()
        if not any(entry["id"] == model_id for entry in settings["models"]):
            raise KeyError(model_id)
        _forget(settings, model_id)
        settings["models"] = [entry for entry in settings["models"] if entry["id"] != model_id]
        save_settings(settings)
    set_key(model_id, None)


def set_default(model_id: str) -> None:
    with _lock:
        settings = load_settings()
        found = get(model_id, settings)
        if found.type != "llm" or not found.enabled:
            raise ValueError("Model mặc định phải là một model LLM đang bật.")
        settings["default"] = model_id
        save_settings(settings)


def set_tasks(chosen: dict) -> None:
    """``{task: model id or None}``; None: the task uses the default model (OCR: none, the local Tesseract only)."""
    with _lock:
        settings = load_settings()
        for task, model_id in chosen.items():
            if task not in TASKS:
                raise ValueError(task)
            if model_id:
                found = get(model_id, settings)
                if found.type != TASK_TYPE[task] or not found.enabled:
                    raise ValueError(f"{TASK_LABELS[task]}: cần một model {TYPE_LABELS[TASK_TYPE[task]]} đang bật.")
            settings["tasks"][task] = model_id or None
        save_settings(settings)


# --- keys ----------------------------------------------------------------------------------------------------------

def _keys() -> dict:
    value = local_secrets.load(KEYS_FILE) if KEYS_FILE.is_file() else None
    return value if isinstance(value, dict) else {}


def key_for(item: Model) -> str | None:
    stored = _keys().get(item.id)
    return stored if isinstance(stored, str) and stored else None


def set_key(model_id: str, key: str | None) -> None:
    with _lock:
        keys = _keys()
        if key:
            keys[model_id] = key
        else:
            keys.pop(model_id, None)
        local_secrets.save(KEYS_FILE, keys)


def key_hint(item: Model) -> str | None:
    """The last 4 characters, so the page can show which key is saved without showing it."""
    key = key_for(item)
    return f"…{key[-4:]}" if key and len(key) > 8 else ("đã có" if key else None)


# --- the version-1 file: sources, order, sign-ins --------------------------------------------------------------------

_V1_SOURCES = {  # the listed sources of version 1 (config/providers.yaml, removed): base URL and key variable
    "gemini": ("Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
    "groq": ("Groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "ollama": ("Ollama", OLLAMA_BASE, None),
}


def _migrate(old: dict) -> dict:
    """Version 1 → 2: every source that could answer becomes models (chat → LLM, vision → OCR), keys move with them.
    Sign-ins (ChatGPT, Claude) are dropped with the sign-in feature; the first source in the old order is the default."""
    new = _empty()
    keys = _keys()
    moved_keys: dict[str, str] = {}
    own = old.get("providers") if isinstance(old.get("providers"), dict) else {}
    custom = {item.get("id"): item for item in old.get("custom", []) if isinstance(item, dict)}
    order = [pid for pid in old.get("order", []) if isinstance(pid, str)]
    for pid in [*order, *[pid for pid in custom if pid not in order]]:
        saved = own.get(pid) or {}
        if pid in custom:
            base, env = custom[pid].get("base_url"), None
            chat = saved.get("chat_model") or custom[pid].get("chat_model")
            vision = saved.get("vision_model") if "vision_model" in saved else custom[pid].get("vision_model")
        elif pid in _V1_SOURCES:
            _, base, env = _V1_SOURCES[pid]
            chat, vision = saved.get("chat_model"), saved.get("vision_model")
        else:
            continue  # chatgpt, claude: signed-in plans, no longer offered
        key = keys.get(pid) if isinstance(keys.get(pid), str) else (os.getenv(env) if env else None)
        if pid != "ollama" and not key:
            continue  # a source without a key never answered
        enabled = bool(saved.get("enabled", True))
        try:
            base = check_base_url(str(base))
        except ValueError:
            continue
        # A listed source's vision model read images; a source the student added had one set to its chat model
        # by default (a DeepSeek reseller reads no image), so only a different one is kept.
        ocr = vision if vision and (pid in _V1_SOURCES or vision != chat) else None
        for type, model_id in (("llm", chat), ("ocr", ocr)):
            if not model_id:
                continue
            fixed = (OLLAMA_ID if type == "llm" else OLLAMA_OCR_ID) if pid == "ollama" else None
            item = {"id": fixed or CUSTOM_PREFIX + secrets.token_hex(4), "type": type,
                    "name": OLLAMA_NAME if pid == "ollama" else str(model_id),  # owner, 2026-12-03: no source
                    "model_id": str(model_id), "base_url": base, "enabled": enabled, "options": {}}
            new["models"].append(item)
            if key:
                moved_keys[item["id"]] = key
            if type == "llm" and enabled and not new["default"]:
                new["default"] = item["id"]
            if type == "ocr" and pid == "ollama" and enabled and not new["tasks"]["ocr"]:
                new["tasks"]["ocr"] = item["id"]  # before, images were read by Ollama's vision model only
    with _lock:
        rest = {name: value for name, value in keys.items() if not name.startswith("signin:") and name not in order
                and name not in custom}
        local_secrets.save(KEYS_FILE, {**rest, **moved_keys})
    logger.info("model settings converted to version 2: %d models", len(new["models"]))
    return new


# --- Ollama on this computer -----------------------------------------------------------------------------------------

_ollama_cache: dict = {}


def ollama_state(refresh: bool = False) -> dict:
    """Ollama on this computer (tests replace this; ``detect_ollama`` is the real check)."""
    return detect_ollama(refresh)


def detect_ollama(refresh: bool = False) -> dict:
    """``state``: ready (running, at least one model), no_model, not_running (installed) or missing; ``models``.
    Asked on the loopback port with a short timeout and remembered for 30 s."""
    now = time.monotonic()
    if not refresh and _ollama_cache.get("until", 0) > now:
        return _ollama_cache["value"]
    import httpx

    try:
        response = httpx.get(OLLAMA_BASE.removesuffix("/v1") + "/api/tags", timeout=0.5)
        names = sorted(str(entry.get("name", "")) for entry in response.json().get("models", []))
        value = {"state": "ready" if names else "no_model", "models": names}
    except (httpx.HTTPError, ValueError, AttributeError):
        installed = OLLAMA_EXE.is_file()  # the app's own copy only, never one installed for Windows
        value = {"state": "not_running" if installed else "missing", "models": []}
    value["suggested_model"] = OLLAMA_MODEL
    _ollama_cache.update(value=value, until=now + OLLAMA_CACHE_SECONDS)
    return value


def use_ollama_model(model_id: str) -> None:
    """The setup pulled ``model_id``: the ``ollama`` entry answers with it (added back if the student removed it),
    and it is the default unless the student chose another model."""
    with _lock:
        settings = load_settings()
        item = next((entry for entry in settings["models"] if entry["id"] == OLLAMA_ID), None)
        if item is None:
            item = {"id": OLLAMA_ID, "type": "llm", "name": OLLAMA_NAME, "base_url": OLLAMA_BASE, "options": {}}
            settings["models"].insert(0, item)
        item.update(model_id=model_id, enabled=True)
        if not settings["default"]:
            settings["default"] = OLLAMA_ID
        save_settings(settings)


# --- which model a task uses ---------------------------------------------------------------------------------------

def chain(task: str, settings: dict | None = None) -> list[Model]:
    """The models to try for ``task``, in order: the conversation's /model choice (LLM tasks), the task's own model,
    then the default model (LLM tasks). Only models that are on."""
    if task not in TASKS:
        raise ValueError(task)
    settings = settings or load_settings()
    by_id = {item.id: item for item in models(settings)}
    wanted = [settings["tasks"].get(task)]
    if TASK_TYPE[task] == "llm":
        picked = session_choice.get()
        wanted = [picked.get("model") if picked else None, *wanted, settings["default"]]
    found: list[Model] = []
    for model_id in wanted:
        item = by_id.get(model_id) if model_id else None
        if item and item.enabled and item.type == TASK_TYPE[task] and item not in found:
            found.append(item)
    return found


def summary(settings: dict | None = None) -> dict:
    """For the settings page and /model: the model each task uses now (None: none)."""
    settings = settings or load_settings()
    return {task: (chain(task, settings)[0].label if chain(task, settings) else None) for task in TASKS}


def readiness() -> dict:
    """For the chat page's hint, never a gate: can the app answer now."""
    if not active():
        return {"router": False, "ready": True, "ollama": None, "default_is_ollama": False}
    settings = load_settings()
    on_ollama = settings["default"] == OLLAMA_ID
    ready = bool(chain("agent", settings)) and bool(chain("answer", settings))
    if on_ollama:
        ready = ready and ollama_state()["state"] == "ready"
    return {"router": True, "ready": ready, "default_is_ollama": on_ollama,
            "ollama": ollama_state() if on_ollama and not ready else None}
