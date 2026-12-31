"""The daily check for new documents, adding the ones the student picks, and dropping those a newer release holds.

``HOME/data/user_corpus/state.json`` keeps the last list, when it was checked and the switch. Only the lists are fetched
on their own; a document is fetched when the student asks for it. Adding runs in one background thread, since reading a
scan takes minutes.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime
from functools import lru_cache

from app.core import guardrails, paths
from app.core.clock import LOCAL_TZ
from app.core.documents.ooxml import Unreadable
from app.core.files import put_in_place
from app.skill_runtime.student_qa.school_updates import catalog, extract, store, web

logger = logging.getLogger(__name__)
EVERY = 24 * 3600
SWITCH = "SCHOOL_UPDATES_AUTO"  # "false": never on its own (tests)
MAX_ITEMS = 300
MAX_SEEN = 3000
MIN_LETTERS = 40  # less than this is no document
GAP = 3  # seconds between two documents of a queue: the school's site answers 429 to requests in a row
WAITS = (30, 90, 180)  # after a 429, before each new try
MAX_WAIT = 300
_lock = threading.RLock()
_checking = threading.Lock()
_stop = threading.Event()  # «Dừng»: ends a wait
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="school-updates")
jobs: dict[str, dict] = {}  # url -> {state: waiting|reading|failed, message, title}


def _file():
    return store.FOLDER / "state.json"


def _read() -> dict:
    try:
        found = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _save(**changes) -> None:
    with _lock:
        store.FOLDER.mkdir(parents=True, exist_ok=True)
        partial = _file().with_suffix(".tmp")
        partial.write_text(json.dumps({**_read(), **changes}, ensure_ascii=False), encoding="utf-8")
        put_in_place(partial, _file())


def set_auto(on: bool) -> None:
    _save(auto=on)


def check() -> None:
    """Fetch the lists. A source that fails keeps what it listed before and says why."""
    with _checking:
        before = _read()
        old = before.get("items") or []
        items, errors = [], []
        for name, listing in catalog.sources():
            try:
                items += [asdict(item) for item in listing()]
            except web.Refused as refused:
                errors.append(f"{name}: {refused}")
                items += [item for item in old if item.get("source") == name]
            except Exception:  # noqa: BLE001 - a page that changed must not stop the others
                logger.exception("school updates: listing %s failed", name)
                errors.append(f"{name}: không đọc được.")
                items += [item for item in old if item.get("source") == name]
        unique = {catalog.normal(item["url"]): item for item in items}
        items = sorted(unique.values(), key=lambda item: item["date"], reverse=True)[:MAX_ITEMS]
        seen = list(before.get("seen") or [])
        known = set(seen)
        # Nothing is «mới» at the first check: everything would be.
        fresh = [url for url in unique if url not in known] if seen else []
        _save(items=items, errors=errors, checked_at=time.time(), fresh=fresh,
              seen=(seen + [url for url in unique if url not in known])[-MAX_SEEN:])


def run_due() -> None:
    """A pass of app/core/background_jobs.py."""
    if os.getenv(SWITCH, "true").strip().lower() == "false":
        return
    state = _read()
    if state.get("auto", True) and time.time() - float(state.get("checked_at") or 0) >= EVERY:
        check()


@lru_cache(maxsize=2)
def _official(corpus: str) -> dict[str, str]:
    """Address -> day it was copied, of every source of the regulations in use."""
    found: dict[str, str] = {}
    for path in (paths.CORPUS / "data" / "corpus_sources").glob("*/meta.json"):
        try:
            meta = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        for key in ("url", "url_moved", "pdf_url", "file_url"):
            url = meta.get(key)
            if isinstance(url, str) and url.startswith("http"):
                day = str(meta.get("retrieved_on") or "")[:10]
                address = catalog.normal(url)
                found[address] = max(day, found.get(address, ""))
    return found


def in_regulations(url: str, date: str) -> bool:
    """The regulations in use hold this document as it was on ``date`` or later. A page changed after the project copied
    it is not held: its newer text stays with the student."""
    copied = _official(str(paths.CORPUS)).get(catalog.normal(url))
    return copied is not None and (not date or copied >= date)


def drop_official() -> list[str]:
    """Remove what a newer release holds; the titles, so the page can say it."""
    dropped = []
    for found_id in store.ids():
        about = store.meta(found_id)
        if in_regulations(str(about.get("url") or ""), str(about.get("date") or "")):
            store.remove(found_id)
            dropped.append(str(about.get("title") or found_id))
    if dropped:
        with _lock:
            _save(dropped=list(dict.fromkeys([*(_read().get("dropped") or []), *dropped]))[-20:])
    return dropped


def preview(url: str) -> dict:
    found = catalog.document(url)
    kept = store.meta(store.doc_id(found.url))  # added before: adding again replaces it, so its files stay ticked
    return {"added": bool(kept), "chosen": list(kept.get("files") or []), "url": found.url, "title": found.title, "date": found.date, "is_pdf": bool(found.data),
            "text": guardrails.untrusted(found.text[:4000], source="school-update"),
            "attachments": [asdict(item) for item in found.attachments]}


def _letters(text: str) -> int:
    return len("".join(text.split()))


def _read_document(url: str, chosen: list[str], tell) -> None:
    tell("Đang tải trang…")
    found = catalog.document(url)
    pieces, scanned = [], False
    if found.data:
        text, scanned = extract.pdf_text(found.data, tell)
        pieces.append(text)
    else:
        pieces.append(found.text)
    # Added from the list, with no file ticked: a page that only carries files is read from them.
    unasked = not chosen and not found.data and _letters(found.text) < MIN_LETTERS
    if unasked:
        chosen = [item.url for item in found.attachments]
    read = []
    offered = {item.url: item.name for item in found.attachments}
    for link in chosen:
        if link not in offered:
            raise web.Refused("Tệp đính kèm này không còn trên trang. Mở lại bản xem trước.")
        tell(f"Đang tải {offered[link]}…")
        try:
            fetched = web.fetch(link, linked=True)
            if not fetched.is_pdf:
                raise web.Refused(f"«{offered[link]}» không tải được dưới dạng PDF (tệp có thể cần đăng nhập).")
            text, from_picture = extract.pdf_text(fetched.data, tell)
        except web.Busy:
            raise  # the whole document is tried again later
        except (web.Refused, Unreadable):
            if unasked:  # the student did not ask for this file: the others still count
                continue
            raise
        scanned = scanned or from_picture
        read.append(link)
        pieces.append(f"## Tệp đính kèm: {offered[link]}\n\n{text}")
    text = "\n\n".join(piece for piece in pieces if piece.strip())
    if _letters(text) < MIN_LETTERS:
        raise web.Refused("Không đọc được chữ nào để thêm. Nếu nội dung nằm trong tệp đính kèm, hãy chọn tệp đó.")
    added = datetime.now(LOCAL_TZ).date().isoformat()
    note = (f"Bạn tự thêm, chưa đối chiếu; {'đăng ' + found.date if found.date else 'chưa rõ ngày đăng'}, lấy ngày {added}. "
            "Nếu khác văn bản khác thì nêu cả hai kèm ngày." + (" " + extract.SCANNED_NOTE if scanned else ""))
    screened = guardrails.untrusted(text, source="school-update")
    store.add(found.url, extract.passages(found.title, screened, note),
              {"title": found.title, "date": found.date, "added": added, "scanned": scanned,
               "attachments": [offered[link] for link in read], "files": read})


def _work(url: str, chosen: list[str]) -> None:
    def tell(message: str) -> None:
        jobs[url] = {**jobs[url], "state": "reading", "message": message}

    with _lock:
        if jobs.get(url, {}).get("state") != "waiting":  # stopped before its turn
            return
        tell("Đang tải trang…")
    try:
        for wait in (*WAITS, None):
            try:
                _read_document(url, chosen, tell)
                break
            except web.Busy as busy:
                if wait is None:
                    raise
                seconds = min(max(wait, busy.after), MAX_WAIT)
                tell(f"Trang của Trường đang giới hạn số lần tải, app chờ {seconds} giây rồi thử lại…")
                if _stop.wait(seconds):
                    jobs.pop(url, None)
                    return
                tell("Đang tải trang…")
        jobs.pop(url, None)
    except web.Busy as busy:
        _forget_waiting()  # the next ones would fail the same way; they stay in the list to add later
        jobs[url] = {**jobs[url], "state": "failed", "message": str(busy)}
    except (web.Refused, Unreadable) as refused:
        jobs[url] = {**jobs[url], "state": "failed", "message": str(refused)}
    except Exception:  # noqa: BLE001 - the page shows it; the thread goes on
        logger.exception("school updates: adding a document failed")
        jobs[url] = {**jobs[url], "state": "failed", "message": "Không thêm được văn bản này."}
    if any(job["state"] == "waiting" for job in list(jobs.values())):
        _stop.wait(GAP)


def add(url: str, chosen: list[str], title: str = "") -> str:
    url = web.check(url)
    with _lock:
        _stop.clear()
        if jobs.get(url, {}).get("state") not in ("waiting", "reading"):
            jobs[url] = {"state": "waiting", "message": "Đang chờ…", "title": title or url}
            _worker.submit(_work, url, list(dict.fromkeys(chosen)))
    return url


def state() -> dict:
    drop_official()
    saved = _read()
    added = [{"id": found_id, **store.meta(found_id)} for found_id in store.ids()]
    mine = {catalog.normal(str(item.get("url") or "")): item["id"] for item in added}
    fresh = set(saved.get("fresh") or [])
    items = []
    for item in saved.get("items") or []:
        address = catalog.normal(item["url"])
        status = ("added" if address in mine else "official" if in_regulations(item["url"], item["date"]) else "")
        items.append({**item, "status": status, "id": mine.get(address), "new": address in fresh})
    return {"auto": saved.get("auto", True), "checked_at": saved.get("checked_at"), "items": items,
            "errors": saved.get("errors") or [], "dropped": saved.get("dropped") or [], "added": added,
            "jobs": [{"url": url, **job} for url, job in list(jobs.items())]}


def stop_waiting() -> None:
    """Forget what has not started and end a wait; the document being read is finished."""
    _stop.set()
    _forget_waiting()


def _forget_waiting() -> None:
    with _lock:
        for url, job in list(jobs.items()):
            if job["state"] == "waiting":
                jobs.pop(url)


def dismiss(url: str) -> None:
    """Forget a failed job."""
    if jobs.get(url, {}).get("state") == "failed":
        jobs.pop(url, None)
