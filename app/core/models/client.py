"""The client the call sites use when the «Cài đặt model» page chose the models (``llm.make_client`` → ``RoutedClient``),
the advanced options laid over a request, the checks on a reply, and «Kiểm tra kết nối» (docs/model_settings.md).

The settings, the model of each task and ``ModelFailed`` are in ``router``; this module reads them as
``model_router.<name>``, so a test that changes them patches ``router``. ``_client`` (one pooled OpenAI client per
endpoint and key) is patched here.
"""
from __future__ import annotations

import contextvars
import logging
import threading
import time
from types import SimpleNamespace

from app.core import progress, tracing
from app.core.models import ollama
from app.core.models import router as model_router
from app.core.settings import is_deepseek

logger = logging.getLogger(__name__)
_lock = threading.Lock()

_clients: dict[tuple, object] = {}

RETRY_WAIT = 1.0      # seconds before the one retry of a call that failed for a passing reason
RETRY_WAIT_MAX = 5.0  # an endpoint that asks for a longer wait (Retry-After) is not called again in this turn
QUOTA_WAIT = 30.0     # with ``wait_for_quota``: the wait for a 429 that does not say how long
QUOTA_WAIT_MAX = 65.0  # … and the longest one: the free limits that pass by themselves are per minute
RETRY_TIMEOUT = 30.0  # seconds the retry gets at most when the first try ran out of time
LOCAL_TIMEOUT = 600.0  # a model on this computer reads a decision in seconds or in minutes, and costs nothing
TOTAL_MARGIN = 10.0   # seconds past the request's timeout before the whole call is given up (``_within``)


def _client(item: model_router.Model, key: str | None):
    from openai import OpenAI

    cache_key = (item.base_url, key)
    with _lock:
        client = _clients.get(cache_key)
        if client is None:
            client = _clients[cache_key] = OpenAI(api_key=key or "none", base_url=item.base_url,
                                                  timeout=model_router.DEFAULT_TIMEOUT, max_retries=0)
    return client


def _within(send, seconds: float, base_url: str):
    """``send()``, given up after ``seconds`` in all, as the SDK's own timeout error (so it is retried once).

    The SDK's timeout is per read: an endpoint that keeps the connection alive without answering never reaches it (a
    decision took 5,397 s on 2026-12-24; whether the machine slept is not known). The call left behind ends by itself
    in its daemon thread and its result is dropped."""
    import httpx
    import openai

    done = threading.Event()
    outcome: dict = {}

    def run() -> None:
        try:
            outcome["value"] = send()
        except BaseException as error:  # noqa: BLE001 - raised again in the waiting thread
            outcome["error"] = error
        finally:
            done.set()

    threading.Thread(target=contextvars.copy_context().run, args=(run,), name="model-call", daemon=True).start()
    if not done.wait(seconds):
        raise openai.APITimeoutError(request=httpx.Request("POST", base_url))
    if "error" in outcome:
        raise outcome["error"]
    return outcome["value"]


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
    elif ollama.here(item):
        options["timeout"] = LOCAL_TIMEOUT
    return options


def _retry_wait(error: BaseException, item: model_router.Model | None = None) -> float | None:
    """Seconds to wait before calling the same model once more, or None when the failure would only repeat (a refused
    key, an unknown model id, a bad request, no credit left, the day's calls used up). A 429, a timeout, a lost connection
    and a 5xx pass; a model with ``wait_for_quota`` waits up to QUOTA_WAIT_MAX for a 429."""
    import httpx
    import openai

    # A timeout is one too; while a stream is read the SDK lets httpx's own errors through.
    if isinstance(error, (openai.APIConnectionError, httpx.TransportError)):
        return RETRY_WAIT
    if not isinstance(error, openai.APIStatusError):
        return None
    if getattr(error, "code", None) == "insufficient_quota":
        return None
    if error.status_code not in (408, 429) and error.status_code < 500:
        return None
    if error.status_code == 429:
        found = model_router.quota(error)
        if found.day or found.none:
            return None
        if item is not None and item.options.get("wait_for_quota"):
            asked = (found.wait or QUOTA_WAIT) + 1
            return asked if asked <= QUOTA_WAIT_MAX else None
    try:
        asked = float(error.response.headers.get("retry-after") or RETRY_WAIT)
    except (AttributeError, TypeError, ValueError):  # no header, or a date
        asked = RETRY_WAIT
    return max(asked, RETRY_WAIT) if asked <= RETRY_WAIT_MAX else None


def _pause(item: model_router.Model, why: str, seconds: float, options: dict, timed_out: bool = False) -> dict:
    """Wait before the retry (Dừng ends it there); the request options of the retry."""
    logger.warning("model %s failed (%s); one more try", item.id, why)
    pieces = [seconds]
    if seconds > RETRY_WAIT_MAX:
        progress.report(f"Chờ lượt miễn phí của {item.label}, khoảng {seconds:.0f} giây")
        pieces = [1.0] * round(seconds)
    for piece in pieces:
        time.sleep(piece)
        progress.checkpoint()  # as safe as the ModelFailed that would be raised here
    if timed_out:
        return {**options, "timeout": min(float(options.get("timeout") or model_router.DEFAULT_TIMEOUT), RETRY_TIMEOUT)}
    return options


def _timed_out(error: BaseException) -> bool:
    import httpx
    import openai
    return isinstance(error, (openai.APITimeoutError, httpx.TimeoutException))


class RoutedClient:
    """``client.chat.completions.create(model="auto", …)`` with the model of one task (the default when it has none)."""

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
        # Only the first model: no fallback to the default or another model (owner, 2026-12-02). A failure that
        # the one retry of the same model does not get past stops the turn.
        item = found[0]
        options = apply_options(item, {**request, **({"timeout": timeout} if timeout else {})})

        def call(options: dict):
            send = _client(item, model_router.key_for(item)).chat.completions.create
            limit = float(options.get("timeout") or model_router.DEFAULT_TIMEOUT) + TOTAL_MARGIN
            return tracing.record_llm(item.model_id, options,
                                      lambda: _within(lambda: send(model=item.model_id, **options), limit, item.base_url),
                                      provider=item.label, name=f"llm:{self.task}")

        # The same model once more after a failure that passes by itself (owner, 2026-12-19); never another model.
        retried = False
        while True:
            try:
                response = call(options)
            except Exception as error:  # noqa: BLE001 - every failure is told to the student, never swallowed by a caller
                wait = None if retried else _retry_wait(error, item)
                if wait is None:
                    logger.warning("model %s failed (%s); the turn stops", item.id, type(error).__name__)
                    raise model_router.ModelFailed(
                        model_router.failed_message(item, model_router.failure_reason(error))) from error
                options = _pause(item, type(error).__name__, wait, options, _timed_out(error))
                retried = True
                continue
            if not options.get("stream") and not retried and _hollow(response):
                options = _pause(item, "empty reply", RETRY_WAIT, options)
                retried = True
                continue
            break
        progress.note_model(item.label)
        if options.get("stream"):
            return _checked_stream(item, response, None if retried else call, options)
        _check_reply(item, response, options)
        return response


def _hollow(response) -> bool:
    """An empty reply that was not cut at the token limit (that one would only be cut again)."""
    try:
        choice = response.choices[0]
        message = choice.message
    except (AttributeError, IndexError, TypeError):
        return False
    return (not str(getattr(message, "content", None) or "").strip() and not getattr(message, "tool_calls", None)
            and getattr(choice, "finish_reason", None) != "length")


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


def _checked_stream(item: model_router.Model, chunks, again=None, options: dict | None = None):
    """A streamed reply passed through; an error while reading it, or no text at all, stops the turn. Before any text
    came, ``again`` (the same call, None when it was already retried) is tried once; after it, the student has seen a
    part of the answer, so the failure stands."""
    text = False
    finish = None
    while True:
        wait = None
        try:
            for chunk in chunks:
                for choice in getattr(chunk, "choices", None) or ():
                    finish = getattr(choice, "finish_reason", None) or finish
                    text = text or bool(getattr(getattr(choice, "delta", None), "content", None))
                yield chunk
        except Exception as error:  # noqa: BLE001 - see RoutedClient.create
            wait = None if text or again is None else _retry_wait(error, item)
            if wait is None:
                logger.warning("model %s failed while streaming (%s); the turn stops", item.id, type(error).__name__)
                raise model_router.ModelFailed(
                    model_router.failed_message(item, model_router.failure_reason(error))) from error
            options = _pause(item, type(error).__name__, wait, options, _timed_out(error))
        else:
            if text:
                return
            if again is None or finish == "length":
                raise model_router.ModelFailed(model_router.failed_message(item, _empty_reason(finish)))
            options = _pause(item, "empty reply", RETRY_WAIT, options)
        try:
            chunks, again = again(options), None
        except Exception as error:  # noqa: BLE001 - the retry's own failure
            logger.warning("model %s failed (%s); the turn stops", item.id, type(error).__name__)
            raise model_router.ModelFailed(
                model_router.failed_message(item, model_router.failure_reason(error))) from error


# --- "Kiểm tra kết nối" --------------------------------------------------------------------------------------------

def ask(item: model_router.Model, key: str, messages: list[dict], timeout: float = 30.0) -> None:
    """One short question with the model's own options, to learn whether ``key`` can use it: the provider's error is raised as
    it is, the answer is not read (a model that thinks may have said nothing yet)."""
    request = apply_options(item, {"max_tokens": 64, "temperature": 0, "response_format": {"type": "json_object"}, "timeout": timeout})
    _client(item, key).chat.completions.create(model=item.model_id, messages=messages, **request)


def test_endpoint(base_url: str, key: str | None, model_id: str | None = None, timeout: float = 10.0, most: int | None = 300) -> dict:
    """List the endpoint's models with the key (no model is called, nothing is used up); ``most`` names at most for the page."""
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
    return {"ok": True, "message": message, "models": names[:most], "missing": missing}
