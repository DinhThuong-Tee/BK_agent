"""Files of the computer renamed, moved or deleted: planned, shown whole, done only as shown, and undone
(docs/computer_files.md «Đổi tên, chuyển, xóa»). What is written in a file is never changed here: that is an edited copy
(file_copies.py; owner, 2026-12-30).

- ``plan``: what the model asked, looked up on the disk. Nothing is touched. ``Plan.mark`` is a hash of all of it: after
  the student's «Cho phép một lần» the plan is made again from the disk, and another mark means a file changed since the
  card was shown, so nothing is done.
- ``apply``: all of it or none. A file to be deleted is first copied into ``KEPT/<id>/`` (in HOME); a failure puts back what
  was already done.
- ``undo``: puts it back, only while every file is still as the agent left it. It also undoes the files written before
  2026-12-30, when the agent still changed files in one chosen folder.
- A ``move`` (another name, another folder, or both) never opens the file, so any kind and size of file can be moved, and
  so can a folder with all that is in it. It goes over nothing, and its undo moves the file or folder back with what the
  student has written in it since.

A file name can reach the model masked («BT1 [tên đã che].docx»): masked_names.py finds the one it stands for, and the card
shows the real name.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import stat
import threading
import time
import uuid
from dataclasses import dataclass

from app.core import masked_names, recycle_bin
from app.core import files as disk
from app.core.paths import HOME
from mcp_servers.services.computer_files import inside, places, reading

logger = logging.getLogger(__name__)

KEPT = HOME / "data" / "file-changes"
KEEP_DAYS = 30
KEEP_SETS = 50
DELETED_FILES = 10       # in one set; moves are one line each, up to the schema's 30
DELETED_BYTES = 20_000_000
COUNT_SECONDS = 2.0      # counting what is in a folder to be moved
RECORD = "record.json"
SHOWN = ("path", "action", "added", "removed", "to", "is_folder")  # of each file, after the change; the last two only of a move
# A file Windows acts on when it is only looked at or opened (a shortcut's icon can call another machine).
_ACTED_ON = {".exe", ".dll", ".com", ".scr", ".pif", ".msi", ".lnk", ".url", ".scf", ".reg", ".hta", ".vbs", ".vbe", ".jse",
             ".wsf", ".wsh", ".library-ms", ".searchconnector-ms", ".cpl", ".inf", ".chm"}
_ACTED_ON_NAMES = {"desktop.ini", "autorun.inf", "thumbs.db"}

CHANGED = "Tệp đã đổi sau khi thẻ hiện ra, nên app chưa làm gì. Xem lại tệp rồi đề xuất lại."
_lock = threading.Lock()


class ChangeError(Exception):
    """The change is refused or could not be made, and no file is changed; the message says why."""


class HalfDone(ChangeError):
    """Writing failed and so did putting some files back: the kept copies stay, and «Hoàn tác» tries again."""


@dataclass
class FileChange:
    path: str               # as shown: "D:/Bài tập/bai1.md"
    target: str             # where it is on the disk
    action: str             # delete | move
    before: bytes | None
    after: bytes | None
    # Of a move, which has no bytes: ``path`` is the old place and ``target`` the new one on the disk.
    to: str | None = None   # the new place as shown
    source: str = ""        # the old place on the disk
    stamp: str = ""         # _stamp of the file or folder
    holds: str = ""         # of a folder: how much is in it, "12 tệp, 3 MB"

    def card(self) -> dict:
        found = {"path": self.path, "action": self.action, "lines": [], "added": 0, "removed": 0}
        if self.action == "move":
            return {**found, "to": self.to, **({"is_folder": True, "size": self.holds} if self.holds else {})}
        return {**found, "size": reading.size(len(self.before))}


@dataclass
class Plan:
    summary: str
    files: list[FileChange]

    @property
    def mark(self) -> str:
        parts = [text for change in self.files
                 for text in (change.target, change.action, _hash(change.before), _hash(change.after), change.source, change.stamp)]
        return hashlib.sha256("\0".join(parts).encode("utf-8", "surrogatepass")).hexdigest()

    def card(self) -> dict:
        return {"type": "file_changes", "summary": self.summary, "files": [change.card() for change in self.files]}


def _hash(data: bytes | None) -> str:
    return "" if data is None else hashlib.sha256(data).hexdigest()


# --- Planning ---------------------------------------------------------------------------------------------------------

def plan(summary: str, changes: list[dict]) -> Plan:
    """The changes as they would be made now. ChangeError when one cannot be made: then none is."""
    if sum(change["action"] == "delete" for change in changes) > DELETED_FILES:
        raise ChangeError(f"Mỗi lần chỉ xóa tối đa {DELETED_FILES} tệp; chia thành nhiều lần.")
    files, seen, known = [], set(), {}
    for change in changes:
        try:
            places.check()
            made = _planned(change, known)
        except (places.Unavailable, inside.Refused) as failure:
            raise ChangeError(str(failure)) from None
        keys = {os.path.normcase(path) for path in (made.target, made.source) if path}
        if keys & seen:
            raise ChangeError(f"«{made.to or made.path}» có hai lần trong một đề xuất; gộp vào một mục hoặc chia thành hai lần.")
        if any(_under(key, other) or _under(other, key) for key in keys for other in seen):
            raise ChangeError(f"«{made.path}» và một mục khác của đề xuất nằm trong nhau, ví dụ một thư mục được chuyển và một tệp "
                              "trong đó; chia thành hai lần, lần sau dùng đường dẫn mới.")
        seen |= keys
        files.append(made)
    return Plan(" ".join(summary.split()), files)


def _under(path: str, folder: str) -> bool:
    return path.startswith(folder + os.sep)


def _planned(change: dict, known: dict[str, str]) -> FileChange:
    place, action = inside.locate(masked_names.real_path(change["path"], known)), change["action"]
    if not place.exists:
        raise ChangeError(f"Không có «{place.shown}» trên máy.")
    if action == "move":
        return _move(place, change, known)
    if change.get("to") is not None:
        raise ChangeError(f"Chỉ action move dùng to («{place.shown}»).")
    return FileChange(place.shown, place.path, action, reading.read_bytes(place, DELETED_BYTES), None)


def _suffix(shown: str) -> str:
    return os.path.splitext(shown.rsplit("/", 1)[-1].lower())[1]


def _refuse_acted_on(shown: str, doing: str) -> None:
    if _suffix(shown) in _ACTED_ON or shown.rsplit("/", 1)[-1].lower() in _ACTED_ON_NAMES:
        raise ChangeError(f"App không {doing} loại tệp như «{shown}» vì Windows có thể tự chạy nó.")


def _move(place: inside.Place, change: dict, known: dict[str, str]) -> FileChange:
    if not change.get("to"):
        raise ChangeError(f"Chuyển «{place.shown}» cần to: đường dẫn mới đầy đủ, đủ cả tên.")
    is_folder = os.path.isdir(place.path)
    if is_folder and places.too_much(place.path):
        raise ChangeError(f"«{place.shown}» là thư mục riêng của Windows hoặc chứa dữ liệu của chương trình, nên app không chuyển.")
    asked = masked_names.real_path(change["to"], known)
    new = inside.locate(asked, folder=is_folder)
    if new.shown[0] != place.shown[0]:
        raise ChangeError(f"App chỉ chuyển trong cùng một ổ đĩa; «{place.shown}» và «{new.shown}» ở hai ổ khác nhau.")
    path, shown = new.path, new.shown
    if new.exists:
        name, old_name = (inside.split(asked)[1] or [""])[-1], os.path.basename(place.path)
        if os.path.normcase(path) == os.path.normcase(place.path) and name != old_name and os.path.normcase(name) == os.path.normcase(old_name):
            path = os.path.join(os.path.dirname(place.path), name)  # only small and capital letters change
            shown = "/".join([*place.shown.split("/")[:-1], name])
        elif os.path.normcase(path) == os.path.normcase(place.path):
            raise ChangeError(f"«{place.shown}» đã ở đúng chỗ đó với tên đó.")
        elif os.path.isdir(path):
            raise ChangeError(f"Đã có thư mục «{shown}»; muốn chuyển vào trong đó thì to phải có cả tên, ví dụ "
                              f"{shown.rstrip('/')}/{old_name}.")
        else:
            raise ChangeError(f"Đã có tệp «{shown}» nên app không chuyển đè lên; chọn tên khác.")
    if _under(os.path.normcase(path), os.path.normcase(place.path)):
        raise ChangeError(f"Không chuyển «{place.shown}» vào chính nó được.")
    if not is_folder:
        _refuse_acted_on(place.shown, "chuyển")
        _refuse_acted_on(shown, "chuyển")
        if _suffix(shown) != _suffix(place.shown):  # a kind the card does not show, such as a .txt that becomes a .bat
            raise ChangeError(f"Giữ nguyên đuôi tệp của «{place.shown}» khi đổi tên; đổi đuôi không đổi được loại tệp.")
    try:
        stamp = _stamp(place.path)
    except OSError:
        stamp = None
    if stamp is None:
        raise ChangeError(f"Không mở được «{place.shown}».")
    return FileChange(place.shown, path, "move", None, None, to=shown, source=place.path, stamp=stamp,
                      holds=_holds(place.path) if is_folder else "")


def _holds(folder: str) -> str:
    """How much is in a folder, for the card: names and sizes only, links not followed, COUNT_SECONDS at most."""
    count, total, unread, waiting, stop = 0, 0, False, [folder], time.monotonic() + COUNT_SECONDS
    while waiting and time.monotonic() < stop:
        try:
            with os.scandir(waiting.pop()) as found:
                for entry in found:
                    if entry.is_dir(follow_symlinks=False):
                        if not inside.is_link(entry.path):
                            waiting.append(entry.path)
                    else:
                        count, total = count + 1, total + entry.stat(follow_symlinks=False).st_size
        except OSError:
            unread = True
    if not count and not waiting and not unread:
        return "trống"
    return f"{'hơn ' if waiting or unread else ''}{count} tệp, {reading.size(total)}"


# --- Writing ----------------------------------------------------------------------------------------------------------

@dataclass
class _Step:
    path: str
    target: str
    expected: bytes | None  # what is there now
    wanted: bytes | None    # what will be there; None: no file

    def ready(self) -> bool:
        return _now(self.target) == self.expected

    def back(self) -> _Step:
        return _Step(self.path, self.target, self.wanted, self.expected)


@dataclass
class _Move:
    path: str
    source: str
    target: str
    stamp: str  # of what is at ``source``; a move keeps it

    @property
    def same_place(self) -> bool:
        """Only small and capital letters of the name change: Windows finds the file under both names."""
        return os.path.normcase(self.source) == os.path.normcase(self.target)

    def ready(self) -> bool:
        return _stamp(self.source) == self.stamp and (self.same_place or not os.path.lexists(self.target))

    def back(self) -> _Move:
        return _Move(self.path, self.target, self.source, self.stamp)


def _step(change: FileChange) -> _Step | _Move:
    if change.action == "move":
        return _Move(change.path, change.source, change.target, change.stamp)
    return _Step(change.path, change.target, change.before, change.after)


def _stamp(path: str) -> str | None:
    """Which state of a file this is, without opening it (a OneDrive file stays in the cloud), or which folder: what is in
    a folder may change, it is moved with all of it. None: neither is there."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None
    if stat.S_ISDIR(info.st_mode):
        return f"folder-{info.st_ino}"
    return f"{info.st_size}-{info.st_mtime_ns}" if stat.S_ISREG(info.st_mode) else None


def _now(target: str) -> bytes | None:
    try:
        with open(target, "rb") as file:
            return file.read()
    except FileNotFoundError:
        return None


def _make_folder(target: str, made: list[str]) -> None:
    parent = os.path.dirname(target)
    missing = []
    while not os.path.isdir(parent):
        missing.append(parent)
        parent = os.path.dirname(parent)
    for path in reversed(missing):
        os.mkdir(path)
        made.append(path)


def _put(step: _Step | _Move, made: list[str]) -> None:
    """Make one file what it should be. ``made``: the folders created for it, outermost first."""
    if isinstance(step, _Move):
        _make_folder(step.target, made)
        # FILE_WAIT for a folder too: it was not just unpacked, so what holds it is a program of the student
        disk.put_in_place(step.source, step.target, disk.FILE_WAIT, new=True)
        return
    if step.wanted is None:
        if not recycle_bin.recycle(step.target):
            os.remove(step.target)  # a copy of it is in KEPT
        return
    _make_folder(step.target, made)
    temporary = os.path.join(os.path.dirname(step.target), f".bk-agent-{uuid.uuid4().hex[:12]}.tmp")
    try:
        with open(temporary, "wb") as file:
            file.write(step.wanted)
            file.flush()
            os.fsync(file.fileno())
        disk.put_in_place(temporary, step.target, new=step.expected is None)
    finally:
        if os.path.lexists(temporary):
            os.remove(temporary)


def _carry_out(steps: list[_Step | _Move], changed: str) -> list[str]:
    """Every step or none: (the folders it created). ChangeError with ``changed`` when a file is not as expected."""
    try:
        if not all(step.ready() for step in steps):
            raise ChangeError(changed)
    except OSError:
        raise ChangeError("Chưa đổi gì: có tệp đang bị chương trình khác giữ. Đóng tệp đó rồi thử lại.") from None
    done: list[_Step | _Move] = []
    made: list[str] = []
    for step in steps:
        try:
            _put(step, made)
            done.append(step)
        except OSError as failure:
            logger.warning("file change not made: %s", type(failure).__name__)
            left = _back(done, made)
            held = "có tệp trong đó" if isinstance(step, _Move) and os.path.isdir(step.source) else "tệp"
            why = f"Chưa đổi được «{step.path}»: {held} đang mở trong chương trình khác, chỉ cho đọc, hoặc thư mục không cho ghi."
            if left:
                raise HalfDone(f"{why} App chưa trả lại được: {', '.join(left)}. Đóng tệp đó rồi bấm «Hoàn tác» ở Cài đặt → "
                               "Tệp trên máy.") from None
            raise ChangeError(f"{why} Không tệp nào bị đổi.") from None
    return made


def _back(done: list[_Step | _Move], made: list[str]) -> list[str]:
    """Undo the finished steps of a set that failed; returns the files that could not be put back."""
    left = []
    for step in reversed(done):
        try:
            _put(step.back(), [])
        except OSError:
            logger.exception("file change not rolled back")
            left.append(step.path)
    _remove_empty(made)
    return left


def _remove_empty(folders: list[str]) -> None:
    for path in reversed(folders):
        try:
            os.rmdir(path)
        except OSError:
            pass  # the student put something in it


def apply(ready: Plan) -> dict:
    """Write the plan; returns its record. ChangeError: nothing is changed."""
    with _lock:
        found = {"id": uuid.uuid4().hex[:16], "at": time.time(), "folder": "", "summary": ready.summary, "state": "writing", "made": [],
                 "files": [{**{key: value for key, value in change.card().items() if key in SHOWN},
                            "target": change.target, "before": _hash(change.before), "after": _hash(change.after)} for change in ready.files]}
        place = KEPT / found["id"]
        try:
            place.mkdir(parents=True)
            for number, change in enumerate(ready.files):
                if change.before is not None:
                    (place / f"{number}.old").write_bytes(change.before)
            _write_record(found)
        except OSError:
            shutil.rmtree(place, ignore_errors=True)
            raise ChangeError("Chưa ghi gì: app không giữ được bản cũ để hoàn tác (ổ đĩa đầy?).") from None
        try:
            found["made"] = _carry_out([_step(change) for change in ready.files], CHANGED)
        except HalfDone:
            raise
        except ChangeError:
            shutil.rmtree(place, ignore_errors=True)
            raise
        found["state"] = "done"
        _write_record(found)
        return public(found)


def _write_record(found: dict) -> None:
    path = KEPT / found["id"] / RECORD
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(found, ensure_ascii=False), encoding="utf-8")
    disk.put_in_place(temporary, path)


def _record(change_id: str) -> dict | None:
    if not re.fullmatch(r"[0-9a-f]{16}", change_id):
        return None
    try:
        found = json.loads((KEPT / change_id / RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(found, dict) or found.get("id") != change_id:
        return None
    if found.get("folder"):  # before 2026-12-30: paths in the one folder the student had chosen
        folder = found["folder"].replace("\\", "/").rstrip("/")
        found["folder"] = ""
        for file in found["files"]:
            file.update({key: f"{folder}/{file[key]}" for key in ("path", "to") if file.get(key)})
    return found


def public(found: dict) -> dict:
    """The record as the page shows it."""
    return {**{key: found[key] for key in ("id", "at", "summary", "state")},
            "files": [{key: file[key] for key in SHOWN if key in file} for file in found["files"]]}


def recent(limit: int = 20) -> list[dict]:
    """The latest sets of changes, newest first."""
    if not KEPT.is_dir():
        return []
    found = [record for record in (_record(place.name) for place in KEPT.iterdir()) if record]
    return [public(record) for record in sorted(found, key=lambda record: -record["at"])[:limit]]


def _move_back(file: dict) -> _Move | None:
    """The step that undoes a move, whatever is in the file by now; None when the file is at its old place already."""
    old, new = (inside.locate(file[key], folder=bool(file.get("is_folder"))) for key in ("path", "to"))
    same = os.path.normcase(old.path) == os.path.normcase(new.path)
    if old.exists and (not same or old.shown.rsplit("/", 1)[-1] == file["path"].rsplit("/", 1)[-1]):
        if new.exists and not same:
            raise ChangeError(f"Chưa hoàn tác: chỗ cũ «{file['path']}» đã có tệp hoặc thư mục khác, nên app không ghi đè.")
        return None
    stamp = _stamp(new.path)
    if stamp is None:
        raise ChangeError(f"Chưa hoàn tác: không còn thấy «{file['to']}».")
    target = os.path.join(os.path.dirname(new.path), file["path"].rsplit("/", 1)[-1]) if same else old.path
    return _Move(file["to"], new.path, target, stamp)


def undo(change_id: str) -> dict:
    """Put every file of the set back as it was; asked again, it only says so. KeyError when it is no longer kept."""
    with _lock:
        found = _record(change_id)
        if found is None:
            raise KeyError(change_id)
        if found["state"] == "undone":
            return public(found)
        steps = []
        for number, file in enumerate(found["files"]):
            try:
                if file["action"] == "move":
                    step = _move_back(file)
                    steps += [step] if step else []
                    continue
                place = inside.locate(file["path"])  # looked at again: a folder may have become a link
                now = _now(place.path)
            except inside.Refused as failure:
                raise ChangeError(f"Chưa hoàn tác: {failure}") from None
            except OSError:
                raise ChangeError(f"Chưa hoàn tác: «{file['path']}» đang bị chương trình khác giữ.") from None
            if _hash(now) == file["before"]:
                continue  # as it was already: the app was closed while it was writing
            if _hash(now) != file["after"]:
                raise ChangeError(f"Chưa hoàn tác: «{file['path']}» đã được sửa sau đó, nên app không ghi đè.")
            old = (KEPT / change_id / f"{number}.old").read_bytes() if file["before"] else None
            steps.append(_Step(file["path"], place.path, now, old))
        _carry_out(steps, "Chưa hoàn tác: tệp vừa đổi.")
        _remove_empty(found["made"])
        found["state"] = "undone"
        _write_record(found)
        return public(found)


def cleanup(now: float | None = None) -> int:
    """Drop the kept copies older than KEEP_DAYS and those past KEEP_SETS; returns how many sets went."""
    now, gone = time.time() if now is None else now, 0
    if not KEPT.is_dir():
        return 0
    with _lock:
        places = sorted((place for place in KEPT.iterdir() if place.is_dir()), key=lambda place: -place.stat().st_mtime)
        for number, place in enumerate(places):
            if number >= KEEP_SETS or now - place.stat().st_mtime > KEEP_DAYS * 86400:
                shutil.rmtree(place, ignore_errors=True)
                gone += 1
    return gone
