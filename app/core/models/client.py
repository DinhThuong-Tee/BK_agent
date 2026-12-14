"""The client the call sites use when the «Cài đặt model» page chose the models (``llm.make_client`` → ``RoutedClient``),
the advanced options laid over a request, the checks on a reply, and «Kiểm tra kết nối» (docs/model_settings.md).

The settings, the model of each task and ``ModelFailed`` are in ``router``; this module reads them as
``model_router.<name>``, so a test that changes them patches ``router``. ``_client`` (one pooled OpenAI client per
endpoint and key) is patched here.
"""
from __future__ import annotations

import logging
import threading
from types import SimpleNamespace

from app.core import progress, tracing
from app.core.models import router as model_router
from app.core.settings import is_deepseek

logger = logging.getLogger(__name__)
_lock = threading.Lock()

_clients: dict[tuple, object] = {}


def _client(item: model_router.Model, key: str | None):
    from openai import OpenAI

    cache_key = (item.base_url, key)
    with _lock:
        client = _clients.get(cache_key)
        if client is None:
            client = _clients[cache_key] = OpenAI(api_key=key or "none", base_url=item.base_url,
                                                  timeout=model_router.DEFAULT_TIMEOUT, max_retries=0)
    return client


def apply_options(item: model_router.Model, request: dict) -> dict:
    """The call site's request with the model's advanced options laid over it."""
    options = dict(request)
    options.pop("extra_body", None)  # "thinking" is decided here, per model
    own = item.options
    for key in ("temperature", "top_p", "max_tokens"):
        if key in own:
            options[key] = own[key]
    if own.get("reasoning_effort"):
        options["reasoning_effort"] = own["reasoning_effort"]
    thinking = own.get("thinking") or "auto"
    if thinking == "auto" and is_deepseek(item.model_id):
        thinking = "disabled"  # as the .env path always sent: without it the model may spend its budget reasoning
    if thinking in ("enabled", "disabled"):
        options["extra_body"] = {"thinking": {"type": thinking}}
    if own.get("timeout_seconds"):
        options["timeout"] = float(own["timeout_seconds"])
    return options


class RoutedClient:
    """``client.chat.completions.create(model="auto", …)`` with the model of one task, then the default model."""

    def __init__(self, task: str, timeout: float | None = None):
        if task not in model_router.TASKS:
            raise ValueError(task)
        self.task = task
        self.timeout = timeout
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, model: str = model_router.AUTO, **request):
        timeout = request.pop("timeout", None) or self.timeout
        found = model_router.chain(self.task)
        if not found:
            raise model_router.ModelFailed(model_router.NO_MODEL)
        # Only the first model: no fallback to the default or another model (owner, 2026-12-02). A failure stops the turn.
        item = found[0]
        options = apply_options(item, {**request, **({"timeout": timeout} if timeout else {})})
        try:
            send = _client(item, model_router.key_for(item)).chat.completions.create
            response = tracing.record_llm(item.model_id, options, lambda: send(model=item.model_id, **options),
                                          provider=item.label, name=f"llm:{self.task}")
        except Exception as error:  # noqa: BLE001 - every failure is told to the student, never swallowed by a caller
            logger.warning("model %s failed (%s); the turn stops", item.id, type(error).__name__)
            raise model_router.ModelFailed(model_router.failed_message(item, model_router.failure_reason(error))) from error
        progress.note_model(item.label)
        if options.get("stream"):
            return _checked_stream(item, response)
        _check_reply(item, response, options)
        return response


def _empty_reason(finish_reason) -> str:
    return ("trả về câu trả lời rỗng vì hết token (max_tokens)" if finish_reason == "length"
            else "trả về câu trả lời rỗng")


def _check_reply(item: model_router.Model, response, options: dict) -> None:
    """An empty reply, or a JSON reply cut at the token limit, is a failure too (it used to try another model)."""
    try:
        choice = response.choices[0]
        message = choice.message
    except (AttributeError, IndexError, TypeError):
        return  # an odd shape is the caller's to read
    finish = getattr(choice, "finish_reason", None)
    text = getattr(message, "content", None)
    if not (text and str(text).strip()) and not getattr(message, "tool_calls", None):
        raise model_router.ModelFailed(model_router.failed_message(item, _empty_reason(finish)))
    if finish == "length" and options.get("response_format"):
        raise model_router.ModelFailed(model_router.failed_message(item, "hết token giữa chừng nên câu trả lời bị cắt"))


def _checked_stream(item: model_router.Model, chunks):
    """A streamed reply passed through; an error while reading it, or no text at all, stops the turn."""
    text = False
    finish = None
    try:
        for chunk in chunks:
            for choice in getattr(chunk, "choices", None) or ():
                finish = getattr(choice, "finish_reason", None) or finish
                text = text or bool(getattr(getattr(choice, "delta", None), "content", None))
            yield chunk
    except Exception as error:  # noqa: BLE001 - see RoutedClient.create
        logger.warning("model %s failed while streaming (%s); the turn stops", item.id, type(error).__name__)
        raise model_router.ModelFailed(model_router.failed_message(item, model_router.failure_reason(error))) from error
    if not text:
        raise model_router.ModelFailed(model_router.failed_message(item, _empty_reason(finish)))


# --- "Kiểm tra kết nối" --------------------------------------------------------------------------------------------

def test_endpoint(base_url: str, key: str | None, model_id: str | None = None, timeout: float = 10.0) -> dict:
    """List the endpoint's models with the key (no model is called, nothing is used up)."""
    import httpx

    try:
        base = model_router.check_base_url(base_url)
    except ValueError as error:
        return {"ok": False, "message": str(error), "models": []}
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        response = httpx.get(base + "/models", headers=headers, timeout=timeout)
    except httpx.HTTPError:
        return {"ok": False, "message": "Không kết nối được tới Base URL này.", "models": []}
    if response.status_code in (401, 403):
        return {"ok": False, "message": "API key không hợp lệ hoặc chưa được cấp quyền.", "models": []}
    if response.status_code >= 400:
        return {"ok": False, "message": f"Máy chủ trả lỗi {response.status_code}.", "models": []}
    try:
        names = sorted(str(entry.get("id", "")).removeprefix("models/") for entry in response.json().get("data", []))
    except (ValueError, AttributeError):
        names = []
    missing = bool(model_id and names and model_id not in names)
    message = f"Kết nối được, máy chủ có {len(names)} model." + (
        f" Không thấy “{model_id}” trong danh sách: kiểm tra lại Model ID." if missing else "")
    return {"ok": True, "message": message, "models": names[:300], "missing": missing}
