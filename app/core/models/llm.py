"""Chat-completion clients for the three model endpoints the app uses: intent, advisory and vision.

Every call site used to build its own ``OpenAI(...)`` client and its own "thinking disabled" option. They now
come from here. Two conventions keep existing tests and patches working:
- ``config`` is the caller's settings object (tests replace a module's ``settings`` with a stub);
- ``factory`` is the caller's ``OpenAI`` name (tests patch ``task_intents.OpenAI``, ``service.OpenAI``, …).
``max_retries`` is always 0: retries are explicit (fallback models), never hidden in the SDK.

Unless a developer set MODEL_SOURCE=env (model_router.active), real clients come from the models on the «Cài đặt
model» page: ``make_client`` returns a ``RoutedClient`` for the task (``answer`` for the regulations answer, ``ocr``
for reading an image, ``agent`` for everything else), and the model lists are ``["auto"]`` so the router picks the
model (docs/model_settings.md). Tests that pass their own ``factory`` keep the old path.
"""
from __future__ import annotations

import os
import threading
from urllib.parse import urlsplit
from typing import Callable, Literal

from app.core import tracing
from app.core.models import client as routed_client
from app.core.models import router as model_router
from app.core.models.router import AUTO
from app.core.settings import is_deepseek, settings as app_settings

Kind = Literal["intent", "advisory", "vision"]


class _LazyOpenAI:
    """Stands for the SDK's ``openai.OpenAI`` without importing the SDK: ``import openai`` costs ~0.9 s, which the
    desktop app paid at start because the modules that name ``OpenAI`` are imported with ``app.main`` (goal 18).
    Calling it imports the SDK and makes a client of its own class, taken from ``openai._client`` where it is defined,
    so a test that replaces the ``openai.OpenAI`` attribute never changes it (as the class taken at import did)."""

    __slots__ = ()

    def __call__(self, *args, **kwargs):
        return _sdk_class()(*args, **kwargs)

    def __repr__(self) -> str:
        return "<lazy openai.OpenAI>"


def _sdk_class():
    import importlib
    return importlib.import_module("openai._client").OpenAI


OPENAI = _LazyOpenAI()  # what modules name ``OpenAI`` (``OpenAI = llm.OPENAI``); tests patch those names


def _openai():
    """``openai.OpenAI`` as it is now: ``OPENAI`` unless a test replaced it, then the test's fake."""
    from openai import OpenAI
    return OPENAI if OpenAI is _sdk_class() else OpenAI


_clients: dict[tuple, object] = {}
_clients_lock = threading.Lock()
_REAL_OPENAI = OPENAI  # the real SDK; any other factory is a test's, never routed or cached


def routed() -> bool:
    """The model router chooses sources (the settings page saved a choice)."""
    return model_router.active()


def make_client(kind: Kind, *, config=None, timeout: float | None = None, factory: Callable | None = None,
                public: bool = False):
    """A client for the agent model, the advisory (answer) model or the vision OCR fallback.

    Real ``openai.OpenAI`` clients are kept per endpoint and key and reused (plan item 2.3): a new
    client per call opened a new HTTPS connection, TLS handshake included, before every model call. They are safe
    to share between threads. A replaced ``factory`` (tests) still gets a fresh call every time."""
    config = config or app_settings
    factory = factory or _openai()
    if factory is _REAL_OPENAI and routed():
        task = "ocr" if kind == "vision" else ("answer" if public and kind == "advisory" else "agent")
        return routed_client.RoutedClient(task, timeout)
    if kind == "intent":
        key, base, default = config.intent_api_key, config.intent_base_url, config.intent_timeout_seconds
    elif kind == "advisory":
        key, base, default = config.deepseek_api_key, config.deepseek_base_url, config.advisory_timeout_seconds
    elif kind == "vision":
        key, base, default = os.environ.get("VISION_API_KEY"), os.environ.get("VISION_BASE_URL"), 30
    else:
        raise ValueError(kind)
    timeout = default if timeout is None else timeout
    if factory is not _REAL_OPENAI:
        return factory(api_key=key, base_url=base, timeout=timeout, max_retries=0)
    # The cache key leaves the timeout out: the agent loop passes its remaining seconds (a new float every call),
    # which grew the cache without bound. Another timeout is a ``with_options`` copy sharing the pooled connection.
    cache_key = (kind, key, base)
    with _clients_lock:
        client = _clients.get(cache_key)
        if client is None:
            client = _clients[cache_key] = factory(api_key=key, base_url=base, timeout=default, max_retries=0)
    client = client if timeout == default else client.with_options(timeout=timeout)
    return tracing.traced(client) if tracing.enabled() else client


def model_ready(config=None, *, task: str = "agent", factory: Callable | None = None) -> bool:
    """Whether to call the model at all. With the router, always: a missing or failing model stops the turn with a
    message (``model_router.ModelFailed``) instead of a fallback answer (owner, 2026-12-02). With MODEL_SOURCE=env, or a
    test's own ``factory``, only when the advisory key is set."""
    config = config or app_settings
    factory = factory or _openai()
    if factory is _REAL_OPENAI and routed():
        return True
    return bool(config.deepseek_api_key)


def vision_host() -> str | None:
    """The host an image goes to when it is read remotely: the router's OCR model, or VISION_BASE_URL with
    MODEL_SOURCE=env. None when there is none."""
    if routed():
        found = _ocr_chain()
        return (urlsplit(found[0].base_url).hostname or None) if found else None
    return urlsplit(os.environ.get("VISION_BASE_URL") or "").hostname or None


def thinking_options(model: str, config=None) -> dict:
    """``thinking: disabled`` for DeepSeek models (also reseller-prefixed ids) when INTENT_DISABLE_THINKING is on."""
    config = config or app_settings
    if getattr(config, "intent_disable_thinking", False) and is_deepseek(model):
        return {"extra_body": {"thinking": {"type": "disabled"}}}
    return {}


def advisory_models(config=None) -> list[str]:
    """The advisory model, then ADVISORY_FALLBACK_MODELS, without duplicates; ``["auto"]`` when routed."""
    config = config or app_settings
    if routed():
        return [AUTO]
    return list(dict.fromkeys([config.advisory_model, *config.advisory_fallback_models]))


def intent_models(config=None) -> list[str]:
    """The agent model (INTENT_MODEL in env mode), then INTENT_FALLBACK_MODELS (at most two); ``["auto"]`` when routed."""
    config = config or app_settings
    if routed():
        return [AUTO]
    return list(dict.fromkeys([config.intent_model, *config.intent_fallback_models]))


def _ocr_chain() -> list:
    """The router's OCR models that can answer now: a model on this computer's Ollama only while Ollama runs and has
    it (before, a vision model that was never pulled made the app ask for consent, then fail with 503)."""
    from app.core.models import ollama as ollama_setup
    return [item for item in model_router.chain("ocr") if ollama_setup.usable(item)]


def vision_model() -> str | None:
    """The model for reading an image remotely, or None when none is configured or it cannot answer now."""
    if routed():
        return AUTO if _ocr_chain() else None
    configured = all(os.getenv(key) for key in ("VISION_API_KEY", "VISION_BASE_URL", "VISION_MODEL"))
    return os.environ["VISION_MODEL"] if configured else None


def first_answer(client, models, *, config=None, on_error: Callable | None = None, **request) -> tuple[str | None, str | None]:
    """Ask each model in turn; the first non-empty text wins. Returns ``(text, model)`` or ``(None, last_error)``.

    An empty answer (a reasoning model that spent its budget) counts as a failure, like an exception.
    """
    last_error = "EmptyResponse"
    for model in models:
        try:
            response = client.chat.completions.create(model=model, **thinking_options(model, config), **request)
            text = (response.choices[0].message.content or "").strip()
        except Exception as exc:
            last_error, text = type(exc).__name__, ""
            if on_error is not None:
                on_error(model, exc)
        if text:
            return text, model
    return None, last_error
