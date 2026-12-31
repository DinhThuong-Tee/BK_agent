"""New versions of the app and of the regulations: looked for once a day, fetched in the background, installed when the
student presses the button, quits the app, or has left it in the tray with nothing to do (desktop/quiet_update.py). Only the
packaged app does any of this, and «Tự cập nhật» turns it off.

``data/updates.json`` keeps what was offered last, so a download cut by closing the app goes on when it opens again. The
installer copies the new version beside the one that runs and then asks the app to quit (scripts/release/bk-agent.iss), so
an installation that fails costs nothing: the app is still there and says so.
"""
from __future__ import annotations

import json
import logging
import shutil
import subprocess
import threading
import time
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.core import backup, download, paths
from app.core.clock import LOCAL_TZ
from app.core.download import MB, Failed, Paused, Remote
from app.core.files import put_in_place
from app.core.updates import feed, opening, regulations, setup_program

logger = logging.getLogger(__name__)
FILE = paths.HOME / "data" / "updates.json"
SOURCE: dict = paths.read_release(paths.PROGRAM).get("updates") or {}  # {"url", "keys"}; empty in the repo: no updates
FIRST_LOOK = 60  # seconds after the app opened
EVERY = 24 * 3600
AGAIN = 3600  # after a look that failed
UNSEEN_EVERY = 24 * 3600  # between two tries of one version in the tray: one that fails must not close the app again and again
ROOM = 700 * MB  # the new version beside the old one, and what it unpacks from

_lock = threading.Lock()
_stop = threading.Event()
_started = time.monotonic()
_now: dict = {"phase": "idle", "message": "", "trouble": "", "failed_at": None, "thread": None, "unseen": False}


class Updates(BaseModel):
    here: bool  # False: this copy does not update itself (the repo)
    auto: bool
    phase: Literal["idle", "checking", "downloading", "waiting", "installing"]
    message: str  # why it waits, or what it fetches besides the app
    trouble: str  # what went wrong last
    ready: bool  # ``version`` has arrived and can be installed
    version: str | None  # newer than this one
    notes: str  # what is new in it
    news: str  # what was new in this one
    done_mb: int
    total_mb: int
    next_corpus: str | None  # regulations in use from the next time the app opens
    checked_at: datetime | None


def _read() -> dict:
    try:
        found = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _save(**changes) -> None:
    with _lock:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        partial = FILE.with_suffix(".tmp")
        partial.write_text(json.dumps({**_read(), **changes}, ensure_ascii=False), encoding="utf-8")
        put_in_place(partial, FILE)


def _tell(phase: str, message: str = "") -> None:
    if _now["phase"] != "installing":  # a download that is just ending does not hide it
        _now.update(phase=phase, message=message)


def _newer(version: str, than: str | None) -> bool:
    return paths.version_key(version) > paths.version_key(than)


def _offer(name: str) -> feed.Offer | None:
    """The one this copy of the app can use, of the last look; never an older one, never one the student went back from."""
    try:
        offer = feed.Offer.model_validate(_read()[name])
    except (KeyError, ValueError):
        return None
    if name == "app":
        return offer if _newer(offer.version, paths.APP_VERSION) and _newer(offer.version, opening.read().get("refused")) else None
    return offer if _newer(offer.version, regulations.newest()) and not _newer(offer.needs_app, paths.APP_VERSION) else None


def _fetched(offer: feed.Offer | None) -> bool:
    return offer is not None and download.size_of(setup_program.file_of(offer.version)) == offer.size


def waiting_version() -> str | None:
    """The one that has arrived and can be installed: the sidebar says so (app/core/about.py)."""
    offer = _offer("app") if SOURCE else None
    return offer.version if _fetched(offer) else None


def state() -> Updates:
    kept, offer = _read(), _offer("app")
    newest = regulations.newest() if SOURCE else None
    last = kept.get("app") or {}
    return Updates(
        here=bool(SOURCE), auto=kept.get("auto", True), phase=_now["phase"], message=_now["message"], trouble=_now["trouble"],
        ready=_fetched(offer), version=offer.version if offer else None, notes=offer.notes if offer else "",
        news=last.get("notes") or "" if last.get("version") == paths.APP_VERSION else "",
        done_mb=round(download.arrived(setup_program.file_of(offer.version)) / MB) if offer else 0,
        total_mb=round(offer.size / MB) if offer else 0,
        next_corpus=newest if newest != paths.CORPUS_VERSION else None,
        checked_at=datetime.fromtimestamp(kept["checked_at"], LOCAL_TZ) if kept.get("checked_at") else None)


# --- looking and fetching -------------------------------------------------------------------------------------------

def set_auto(on: bool) -> None:
    _save(auto=on)
    if not on:
        _stop.set()


def look() -> None:
    """Look now, and fetch what there is. Does nothing while a look or an installation goes on."""
    with _lock:
        if not SOURCE or _now["phase"] == "installing" or (_now["thread"] and _now["thread"].is_alive()):
            return
        _stop.clear()
        _now.update(phase="checking", message="", trouble="", thread=threading.Thread(target=_run, name="updates", daemon=True))
        _now["thread"].start()


def due(now: float | None = None) -> bool:
    now, kept = time.time() if now is None else now, _read()
    if not SOURCE or not kept.get("auto", True) or time.monotonic() - _started < FIRST_LOOK:
        return False
    if _now["failed_at"] is not None and 0 <= now - _now["failed_at"] < AGAIN:
        return False
    if not 0 <= now - (kept.get("checked_at") or 0) < EVERY:  # also when the clock was set back
        return True
    offer = _offer("app")
    return _offer("corpus") is not None or offer is not None and not _fetched(offer)


def run_due() -> None:
    """The background job (app/main.py)."""
    if _now["phase"] == "idle" and due():
        look()


def _run() -> None:
    import httpx

    trouble = ""
    try:
        found = feed.fetch(SOURCE["url"], SOURCE["keys"])
        _save(checked_at=time.time(), **found.model_dump(include={"app", "corpus"}))
        setup_program.FOLDER.mkdir(parents=True, exist_ok=True)
        _fetch_regulations()
        _fetch_app()
    except Paused:
        pass
    except Failed as error:
        trouble = str(error)
    except feed.Untrusted as error:
        logger.error("updates: the feed is refused: %s", error)
        trouble = "Thông tin về bản mới không có chữ ký hợp lệ nên app không dùng. Thử lại bằng mạng khác."
    except httpx.HTTPError as error:
        logger.warning("updates: no look today (%s)", type(error).__name__)
        trouble = "Chưa kiểm tra được bản mới vì không kết nối được tới nơi tải."
    except OSError:
        logger.exception("updates: cannot write")
        trouble = download.CANNOT_WRITE
    except Exception:  # noqa: BLE001 - logged; the page gets a plain message
        logger.exception("updates: failed")
        trouble = "Chưa lấy được bản mới do lỗi không mong muốn. App sẽ tự thử lại."
    _now["failed_at"] = time.time() if trouble else None
    if trouble:
        _now["trouble"] = trouble
    _tell("idle")


def _fetch_regulations() -> None:
    offer = _offer("corpus")
    if offer is None:
        return
    archive = setup_program.FOLDER / f"quy-che-{offer.version}.zip"
    download.fetch(Remote(offer.url, offer.size, offer.sha256), archive, _stop, lambda phase, why: _tell(phase, why or "Đang tải quy chế mới."))
    try:
        regulations.unpack(archive, offer.version)
    finally:
        archive.unlink(missing_ok=True)
    logger.info("updates: regulations %s from the next start", offer.version)


def _fetch_app() -> None:
    offer = _offer("app")
    if offer is None:
        return
    target = setup_program.file_of(offer.version)
    download.check_room(setup_program.FOLDER, offer.size - download.arrived(target), spare=ROOM)
    download.fetch(Remote(offer.url, offer.size, offer.sha256), target, _stop, _tell)


# --- installing -----------------------------------------------------------------------------------------------------

def install(unseen: bool = False) -> None:
    """The button: the installer shows its progress, asks the app to quit when the new version has arrived beside this one,
    and opens it again. Returns at once; what goes wrong is told in ``trouble``. ``unseen``: for an app in the tray, without a
    window of the installer; it opens in the tray again, and what goes wrong is only logged."""
    with _lock:
        if _now["phase"] == "installing":
            return
        if not _fetched(_offer("app")):
            raise Failed("Chưa có bản mới nào tải xong để cài.")
        _stop.set()
        _now.update(phase="installing", message="", trouble="", unseen=unseen)
    threading.Thread(target=_install_now, args=(unseen,), name="updates-setup", daemon=True).start()


def may_install_unseen(now: float | None = None) -> bool:
    """A version has arrived that may be installed without the student, and was not tried so within the day."""
    if not SOURCE or _now["phase"] != "idle":
        return False
    now, kept, offer = time.time() if now is None else now, _read(), _offer("app")
    tried = kept.get("unseen") or {}
    return kept.get("auto", True) and _fetched(offer) and (
        tried.get("to") != offer.version or not 0 <= now - tried.get("at", 0) < UNSEEN_EVERY)


def installing_unseen() -> bool:
    return _now["phase"] == "installing" and bool(_now.get("unseen"))


def _install_now(unseen: bool = False) -> None:
    offer = _offer("app")
    if unseen and offer:  # before the app is closed: the version that opens next, this one or the new one, reads it
        _save(unseen={"to": offer.version, "at": time.time()})
    try:
        code = _start_setup(by_hand=not unseen, switches=("/VERYSILENT", "/OPEN=tray") if unseen else ("/SILENT", "/OPEN=1")).wait()
        # Asked to quit, the app is gone before the installer is. So whoever comes here has not been updated.
        logger.error("updates: the installer ended with %s, see %s", code, setup_program.LOG)
        _save(installing=None)
        trouble = ("Chưa đổi được sang bản mới vì app chưa đóng hẳn hoặc chương trình khác đang mở tệp của app. " if code == setup_program.NOT_SWAPPED
                   else "Bộ cài dừng giữa chừng. ") + "Bản đang dùng vẫn nguyên; bạn cài lại được bất cứ lúc nào."
    except Failed as error:
        trouble = str(error)
    except Exception:  # noqa: BLE001 - logged; the page gets a plain message
        logger.exception("updates: the installer did not start")
        trouble = "Chưa chạy được bộ cài. Bản đang dùng vẫn nguyên; thử lại, hoặc tải bộ cài từ trang tải của BK-Agent rồi chạy tay."
    if unseen and offer:  # the app was not closed, so trying again costs the student nothing: within the hour, not the day
        _save(unseen={"to": offer.version, "at": time.time() - UNSEEN_EVERY + AGAIN})
        logger.warning("updates: not installed from the tray: %s", trouble)
    _now.update(phase="idle", trouble="" if unseen else trouble, unseen=False)


def _start_setup(by_hand: bool, switches: tuple[str, ...]) -> subprocess.Popen:
    """The file is checked again here: it may have waited on the disk for weeks."""
    offer = _offer("app")
    if not _fetched(offer):
        raise Failed("Chưa có bản mới nào tải xong để cài.")
    file = setup_program.file_of(offer.version)
    if download.sha256(file) != offer.sha256:
        file.unlink(missing_ok=True)
        raise Failed("Tệp bản mới đã bị thay đổi trên máy nên app không cài. App sẽ tải lại.")
    free = shutil.disk_usage(paths.PROGRAM).free
    if free < ROOM:
        raise Failed(f"Ổ đĩa chỉ còn {free / MB:,.0f} MB, cần ít nhất {ROOM / MB:,.0f} MB để cài bản mới.".replace(",", "."))
    backup.keep_copy(f"trước khi lên bản {offer.version}")
    _save(installing={"to": offer.version, "by_hand": by_hand})
    logger.info("updates: installing %s", offer.version)
    return setup_program.run(offer.version, *switches)


def install_when_quitting() -> None:
    """After «Thoát hẳn»: unseen, and given up when the student has opened the app again meanwhile. Best effort: the page
    offers the version again next time."""
    if SOURCE and _read().get("auto", True) and _now["phase"] != "installing" and _fetched(_offer("app")):
        try:
            _start_setup(by_hand=False, switches=("/VERYSILENT", "/IFCLOSED=1"))
        except Exception:  # noqa: BLE001
            logger.warning("updates: not installed when quitting", exc_info=True)


def on_startup() -> None:
    """Say so when the last installation did not come through, and drop what this version no longer needs."""
    if not SOURCE:
        return
    was = _read().get("installing")
    if was:
        _save(installing=None)
        if was.get("by_hand") and was.get("to") != paths.APP_VERSION:
            _now["trouble"] = f"Lần cài bản {was.get('to')} vừa rồi chưa xong. Bản đang dùng vẫn nguyên; bạn cài lại được bất cứ lúc nào."
    offer = _offer("app")
    setup_program.keep_only({paths.APP_VERSION, opening.read().get("before"), offer.version if offer else None})
    regulations.clean()
