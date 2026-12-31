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
from app.skill_runtime.student_qa.school_updates import catalog, extract, files, search, store, web

logger = logging.getLogger(__name__)
EVERY = 24 * 3600
SWITCH = "SCHOOL_UPDATES_AUTO"  # "false": never on its own (tests)
MAX_ITEMS = 300
MAX_SEEN = 3000
MIN_LETTERS = 40  # less than this is no document
GAP = 3  # seconds between two documents of a queue and before each attachment: the school's site answers 429 to requests in a row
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
    kept = store.meta(store.doc_id(found.url))  # added before: what the student left out then stays out
    left_out = set(kept.get("left_out") or [])
    return {"added": bool(kept), "chosen": [item.url for item in found.attachments if item.url not in left_out], "url": found.url, "title": found.title, "date": found.date, "is_pdf": bool(found.data),
            "text": guardrails.untrusted(found.text[:4000], source="school-update"),
            "attachments": [asdict(item) for item in found.attachments]}


def _letters(text: str) -> int:
    return len("".join(text.split()))


def _read_files(chosen: list[catalog.Attachment], had: set[str], texts: dict[str, tuple[str, bool]], tell) -> list[dict]:
    """Read ``chosen`` into ``texts`` (address -> text, from a picture); the ones that could not be read, and why.
    One bad file does not stop the others, unless the copy in the corpus holds it (``had``): replacing would lose it."""
    unread = []
    for number, item in enumerate(chosen, 1):
        if item.url in texts:  # read before the site asked to wait
            continue
        where = f"Tệp đính kèm {number}/{len(chosen)}: "
        tell(f"{where}đang tải {item.name}…")
        _stop.wait(GAP)
        try:
            fetched = web.fetch(item.url, linked=True)
            text, from_picture = files.text(fetched.data, lambda message: tell(where + message))
            if not text.strip():
                raise web.Refused("Không đọc được chữ nào trong tệp.")
            texts[item.url] = text, from_picture
            continue
        except web.Busy:
            raise  # tried again later, from this file on
        except (web.Refused, Unreadable) as failure:
            why = str(failure)
        except Exception:  # noqa: BLE001 - a broken PDF must not lose the page and the other files
            logger.exception("school updates: reading an attachment failed")
            why = "Không đọc được tệp này."
        if item.url in had:
            raise web.Refused(f"Lần này không đọc được «{item.name}» nên bản cũ trong kho được giữ nguyên. {why} "
                              "Thử lại sau, hoặc bỏ tích tệp đó rồi cập nhật.")
        unread.append({"name": item.name, "url": item.url, "why": why})
    return unread


def _read_document(url: str, chosen: list[str] | None, tell, texts: dict[str, tuple[str, bool]]) -> None:
    """``chosen``: the attachments to read with the page; None is all of them, but what the student left out before."""
    tell("Đang tải trang…")
    found = catalog.document(url)
    kept = store.meta(store.doc_id(found.url))
    pieces, scanned = [found.text], False
    if found.data:
        text, scanned = files.text(found.data, tell)
        pieces = [text]
    offered = {item.url: item for item in found.attachments}
    # A page that only carries files is read from them, also when none is ticked.
    if chosen is None:
        chosen = [link for link in offered if link not in (kept.get("left_out") or [])]
    if not chosen and not found.data and _letters(found.text) < MIN_LETTERS:
        chosen = list(offered)
    if any(link not in offered for link in chosen):
        raise web.Refused("Tệp đính kèm này không còn trên trang. Mở lại bản xem trước.")
    unread = _read_files([offered[link] for link in chosen], set(kept.get("files") or []), texts, tell)
    read = [link for link in chosen if link in texts]
    for link in read:
        scanned = scanned or texts[link][1]
        pieces.append(f"{extract.ATTACHMENT}{offered[link].name}\n\n{texts[link][0]}")
    text = "\n\n".join(piece for piece in pieces if piece.strip())
    if _letters(text) < MIN_LETTERS:
        raise web.Refused(f"Không đọc được tệp đính kèm nào của bài này. {unread[0]['why']}" if unread
                          else "Không đọc được chữ nào để thêm.")
    added = datetime.now(LOCAL_TZ).date().isoformat()
    note = (f"Bạn tự thêm, chưa đối chiếu; {'đăng ' + found.date if found.date else 'chưa rõ ngày đăng'}, lấy ngày {added}. "
            "Nếu khác văn bản khác thì nêu cả hai kèm ngày." + (" " + extract.SCANNED_NOTE if scanned else ""))
    screened = guardrails.untrusted(text, source="school-update")
    store.add(found.url, extract.passages(found.title, screened, note),
              {"title": found.title, "date": found.date, "added": added, "scanned": scanned,
               "attachments": [offered[link].name for link in read], "files": read, "unread": unread, "reader": store.READER,
               "left_out": [link for link in offered if link not in chosen]})
    search.refresh()  # its E5 vectors, in the background


def _work(url: str, chosen: list[str] | None) -> None:
    def tell(message: str) -> None:
        jobs[url] = {**jobs[url], "state": "reading", "message": message}

    with _lock:
        if jobs.get(url, {}).get("state") != "waiting":  # stopped before its turn
            return
        tell("Đang tải trang…")
    try:
        texts: dict[str, tuple[str, bool]] = {}  # the attachments read so far: a wait does not read them again
        tried = had = 0
        while True:
            try:
                _read_document(url, chosen, tell, texts)
                break
            except web.Busy as busy:
                if len(texts) > had:  # it went on since the last wait
                    tried, had = 0, len(texts)
                if tried == len(WAITS):
                    raise
                seconds = min(max(WAITS[tried], busy.after), MAX_WAIT)
                tried += 1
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


def add(url: str, chosen: list[str] | None = None, title: str = "") -> str:
    """Queue one document. ``chosen``: the attachments to read with it; None is all of them."""
    url = web.check(url)
    with _lock:
        _stop.clear()
        if jobs.get(url, {}).get("state") not in ("waiting", "reading"):
            jobs[url] = {"state": "waiting", "message": "Đang chờ…", "title": title or url}
            _worker.submit(_work, url, None if chosen is None else list(dict.fromkeys(chosen)))
    return url


def state() -> dict:
    drop_official()
    saved = _read()
    added = [{"id": found_id, **(about := store.meta(found_id)), "old": store.is_old(about)} for found_id in store.ids()]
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
