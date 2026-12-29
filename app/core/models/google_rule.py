"""Which models may be given Google Calendar data (owner, 2026-12-30; docs/google_calendar.md).

Google's user data policy forbids passing Calendar data to a service that trains AI on it. Gemini's free plan and some of
OpenRouter's models do, DeepSeek's policy names training and does not say the API is left out, and the app cannot see which
plan a key belongs to: these hosts get no Google Calendar data until
the student says, for that model, that its plan does not train on what it receives (option ``google_calendar``, «Nâng
cao» in «Cài đặt model»). A new key or address asks again (``router.update_model``).

The rule holds for a turn as a whole: the agent's model reads the calendar and the answer's model writes from it, so one
of them on the list is enough. With MODEL_SOURCE=env a developer chose the endpoints, and nothing is held back.
"""
from __future__ import annotations

from urllib.parse import urlsplit

from app import chat_store
from app.core import google_data
from app.core.models import router as model_router

HOSTS = ("generativelanguage.googleapis.com", "openrouter.ai", "deepseek.com")
HIDDEN = "[Phần này có dữ liệu lịch Google nên app không gửi cho model đang dùng.]"
WHY = ("Chưa đọc lịch Google, vì {model} có thể dùng nội dung nhận được để huấn luyện AI. Lịch Google có thể vẫn có việc, "
       "đừng coi là trống. Muốn xem cả lịch Google: chọn model khác, hoặc xác nhận gói đang dùng không huấn luyện AI ở Cài đặt "
       "model → Nâng cao.")


def may_train(item: model_router.Model) -> bool:
    host = (urlsplit(item.base_url).hostname or "").lower()
    return any(host == name or host.endswith("." + name) for name in HOSTS)


def blocked() -> model_router.Model | None:
    """The model of this turn that must not get Google Calendar data, or None."""
    if not model_router.active():
        return None
    settings = model_router.load_settings()
    for task in ("agent", "answer"):
        for item in model_router.chain(task, settings)[:1]:
            if may_train(item) and not item.options.get("google_calendar"):
                return item
    return None


def why(item: model_router.Model) -> str:
    return WHY.format(model=item.label)


def visible(session: str, rows: list, upto: int = 0) -> tuple[list, bool]:
    """``rows`` [(id, role, text)] of a conversation as this turn's model may read them, and whether the summary of its
    messages up to ``upto`` may be read too. For a model that may read all, the turn is marked when it does."""
    marked = chat_store.google_messages(session)
    if not marked:
        return rows, True
    folded = any(message <= upto for message in marked)
    if blocked() is None:
        if folded or any(row[0] in marked for row in rows):
            google_data.mark("earlier")
        return rows, True
    return without(rows, marked), not folded


def without(rows: list, marked) -> list:
    return [(row[0], row[1], HIDDEN) if row[0] in marked else row for row in rows]


def for_notes(session: str, rows: list) -> list:
    """``rows`` as the memory's review reads them: a note outlives the conversation and goes to every later model, so
    the answers written from a Google read are left out whatever model reviews."""
    marked = {message for message, how in chat_store.google_messages(session).items() if how == "read"}
    return without(rows, marked) if marked else rows


def check_run(work: dict, reads: list) -> list:
    """An agent run going on, and the earlier questions' ``reads`` (agent/read_cache.py), as this turn's model may see
    them: for a model that must not get Google data, a run is taken back to before its first Google read (the steps
    after it, and the model's notes on them, may repeat what it found) and such earlier reads are dropped."""
    def google(item) -> bool:
        return isinstance(item.get("result"), dict) and bool(item["result"].get(google_data.RESULT_KEY))

    trace = work.get("trace") or []
    first = next((index for index, item in enumerate(trace) if google(item)), None)
    if first is None and not any(map(google, reads)):
        return reads
    if blocked() is None:
        google_data.mark("earlier")
        return reads
    if first is not None:
        gone = trace[first]
        work["trace"] = [*trace[:first], {"tool": gone["tool"], "arguments": gone.get("arguments") or {}, "error": HIDDEN}]
    return [item for item in reads if not google(item)]
