"""Changes to files of the work folder: planned, shown whole, written only as shown, and undone
(docs/work_folder.md; docs/packaging_plan.md, bước 8g).

- ``plan``: what the model asked, as bytes before and after for each file, with every changed line for the card. Nothing
  is written. ``Plan.mark`` is a hash of all of it: after the student's «Cho phép một lần» the plan is made again from
  the disk, and another mark means a file changed since the card was shown, so nothing is written.
- ``apply``: all the files or none. Each old file is first copied into ``KEPT/<id>/`` (in HOME, not in the student's
  folder), each new one is written beside its place and moved in; a failure puts back what was already done.
- ``undo``: puts the kept copies back, only while every file is still as the agent left it.
- A ``move`` (another name, another folder, or both) never opens the file, so any kind and size of file can be moved. It
  goes over nothing, and its undo moves the file back with what the student has written in it since.

The model sees text with the student's personal data masked (app/core/pii.py). An edit is therefore made on the file
itself, and one that names a masked part is refused: the words «đã che» must never reach a file. A file name can be
masked too («BT1 [tên đã che].docx»): ``_unmasked`` finds the one it stands for, and the card shows the real name.
"""
from __future__ import annotations

import codecs
import difflib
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
from bisect import bisect_right
from dataclasses import dataclass, field
from pathlib import Path

from app.core import recycle_bin
from app.core.files import put_in_place
from app.core.paths import HOME
from app.core.pii import redact_user_text
from mcp_servers.services.work_folder import folder as work_folder
from mcp_servers.services.work_folder import inside, reading, secrets_kept

logger = logging.getLogger(__name__)

KEPT = HOME / "data" / "file-changes"
KEEP_DAYS = 30
KEEP_SETS = 50
WRITTEN_FILES = 10       # files edited, created or deleted in one set; moves are one line each, up to the schema's 30
NEW_CHARS = 8_000        # new text of one set of changes: the student reads all of it on the card
EDITED_BYTES = 512_000   # the largest file an edit is made in
DELETED_BYTES = 20_000_000
LINE_CHARS = 4_000       # a changed line longer than this cannot be read on the card
CONTEXT_LINES = 3
CONTEXT_CHARS = 300
RECORD = "record.json"
SHOWN = ("path", "action", "added", "removed", "to")  # of each file, after the change; ``to`` only of a move
MASKED = re.compile(r"\[[^\[\]\n]{0,40}đã che[^\[\]\n]{0,40}\]|\[BK-Agent đã chặn")
# Not text, or a file Windows acts on when it is only looked at or opened (a shortcut's icon can call another machine).
_NOT_TEXT = {".docx", ".doc", ".docm", ".xlsx", ".xls", ".xlsm", ".pptx", ".ppt", ".pdf", ".odt", ".rtf", ".png", ".jpg",
             ".jpeg", ".gif", ".bmp", ".webp", ".ico", ".zip", ".rar", ".7z", ".gz", ".tar", ".mp3", ".mp4", ".wav", ".avi",
             ".mkv", ".sqlite", ".sqlite3", ".db", ".pyc", ".class", ".jar", ".o", ".so"}
_ACTED_ON = {".exe", ".dll", ".com", ".scr", ".pif", ".msi", ".lnk", ".url", ".scf", ".reg", ".hta", ".vbs", ".vbe", ".jse",
             ".wsf", ".wsh", ".library-ms", ".searchconnector-ms", ".cpl", ".inf", ".chm"}
_ACTED_ON_NAMES = {"desktop.ini", "autorun.inf", "thumbs.db"}

CHANGED = "Tệp trong thư mục đã đổi sau khi thẻ hiện ra, nên app chưa ghi gì. Đọc lại tệp rồi đề xuất lại."
HIDDEN_NAME = ("«{path}» có phần tên app đã che trước khi gửi cho model, và app không tìm được đúng một tệp hay thư mục như vậy. Khi "
               "chuyển tệp thì chép nguyên tên cũ; đặt tên mới thì không dùng phần đã che, hoặc báo sinh viên tự làm.")
_lock = threading.Lock()


class ChangeError(Exception):
    """The change is refused or could not be made, and no file is changed; the message says why."""


class HalfDone(ChangeError):
    """Writing failed and so did putting some files back: the kept copies stay, and «Hoàn tác» tries again."""


@dataclass
class FileChange:
    path: str               # as shown: "bai-tap/bai1.md"
    target: str             # where it is on the disk
    action: str             # edit | create | delete | move
    before: bytes | None
    after: bytes | None
    lines: list[dict] = field(default_factory=list)
    # Of a move, which has no bytes: ``path`` is the old place and ``target`` the new one on the disk.
    to: str | None = None   # the new place as shown
    source: str = ""        # the old place on the disk
    stamp: str = ""         # _stamp of the file

    def card(self) -> dict:
        found = {"path": self.path, "action": self.action, "lines": self.lines,
                 "added": sum(line["kind"] == "add" for line in self.lines),
                 "removed": sum(line["kind"] == "del" for line in self.lines)}
        if self.action == "move":
            return {**found, "to": self.to}
        return {**found, "size": reading.size(len(self.before))} if self.action == "delete" else found


@dataclass
class Plan:
    root: str
    summary: str
    files: list[FileChange]

    @property
    def mark(self) -> str:
        parts = [self.root, *(text for change in self.files
                              for text in (change.target, change.action, _hash(change.before), _hash(change.after), change.source, change.stamp))]
        return hashlib.sha256("\0".join(parts).encode("utf-8", "surrogatepass")).hexdigest()

    def card(self) -> dict:
        return {"type": "file_changes", "folder": self.root, "summary": self.summary, "files": [change.card() for change in self.files]}


def _hash(data: bytes | None) -> str:
    return "" if data is None else hashlib.sha256(data).hexdigest()


# --- Planning ---------------------------------------------------------------------------------------------------------

def plan(summary: str, changes: list[dict]) -> Plan:
    """The changes as they would be made now. ChangeError when one cannot be made: then none is."""
    try:
        root = work_folder.current()
    except work_folder.Unavailable as failure:
        raise ChangeError(str(failure)) from None
    written = sum(len(change.get("content") or "") + sum(len(edit["new"]) for edit in change.get("edits") or ()) for change in changes)
    if written > NEW_CHARS:
        raise ChangeError(f"Mỗi lần chỉ đề xuất tối đa {NEW_CHARS} ký tự mới (đang là {written}); chia thành nhiều lần.")
    if sum(change["action"] != "move" for change in changes) > WRITTEN_FILES:
        raise ChangeError(f"Mỗi lần chỉ sửa, tạo, xóa tối đa {WRITTEN_FILES} tệp; chia thành nhiều lần.")
    files, seen = [], set()
    for change in changes:
        try:
            made = _planned(root, change)
        except inside.Refused as failure:
            raise ChangeError(str(failure)) from None
        keys = {os.path.normcase(path) for path in (made.target, made.source) if path}
        if keys & seen:
            raise ChangeError(f"«{made.to or made.path}» có hai lần trong một đề xuất; gộp vào một mục hoặc chia thành hai lần.")
        seen |= keys
        files.append(made)
    return Plan(str(root), " ".join(summary.split()), files)


def _planned(root: Path, change: dict) -> FileChange:
    known: dict[str, str] = {}
    place, action = inside.locate(root, _unmasked(root, change["path"], known)), change["action"]
    if not place.shown:
        raise ChangeError("Cần đường dẫn của một tệp.")
    if action != "move" and change.get("to") is not None:
        raise ChangeError(f"Chỉ action move dùng to («{place.shown}»).")
    if action == "create":
        return _create(place, change)
    if not place.exists:
        raise ChangeError(f"Không có tệp «{place.shown}» trong thư mục làm việc.")
    if action == "delete":
        return FileChange(place.shown, place.path, action, reading.read_bytes(place, DELETED_BYTES), None)
    if action == "move":
        return _move(root, place, change, known)
    return _edit(place, change)


def _unmasked(root: Path, path: str, known: dict[str, str]) -> str:
    """``path`` with the real name wherever the model was given a masked one: from ``known`` (filled here), else the only
    name in that folder that is masked like it. ChangeError when there is none, or more than one."""
    if not MASKED.search(path):
        return path
    real: list[str] = []
    for name in inside.names(path):
        if MASKED.search(name):
            if name not in known:
                folder = inside.locate(root, "/".join(real))  # refuses a link before its names are looked at
                try:
                    alike = [entry for entry in os.listdir(folder.path) if redact_user_text(entry) == name]
                except OSError:
                    alike = []
                if len(alike) != 1:
                    raise ChangeError(HIDDEN_NAME.format(path=path))
                known[name] = alike[0]
            name = known[name]
        real.append(name)
    return "/".join(real)


def _suffix(shown: str) -> str:
    return os.path.splitext(shown.rsplit("/", 1)[-1].lower())[1]


def _refuse_acted_on(shown: str, doing: str) -> None:
    if _suffix(shown) in _ACTED_ON or shown.rsplit("/", 1)[-1].lower() in _ACTED_ON_NAMES:
        raise ChangeError(f"App không {doing} loại tệp như «{shown}» vì Windows có thể tự chạy nó.")


def _refuse_kind(place: inside.Place) -> None:
    if _suffix(place.shown) in _NOT_TEXT:
        raise ChangeError(f"«{place.shown}» không phải tệp chữ; app chỉ tạo và sửa được tệp chữ, ví dụ .txt, .md, .csv, .py.")
    _refuse_acted_on(place.shown, "tạo hoặc sửa")


def _move(root: Path, place: inside.Place, change: dict, known: dict[str, str]) -> FileChange:
    if not change.get("to") or change.get("content") is not None or change.get("edits"):
        raise ChangeError(f"Chuyển «{place.shown}» chỉ cần to: đường dẫn mới, đủ cả tên tệp.")
    if os.path.isdir(place.path):
        raise ChangeError(f"«{place.shown}» là thư mục; app chỉ đổi tên và chuyển từng tệp.")
    asked = _unmasked(root, change["to"], known)
    new = inside.locate(root, asked)
    path, shown = new.path, new.shown
    if new.exists:
        name, old_name = inside.names(asked)[-1] if new.shown else "", os.path.basename(place.path)
        if os.path.normcase(path) == os.path.normcase(place.path) and name != old_name and os.path.normcase(name) == os.path.normcase(old_name):
            path = os.path.join(os.path.dirname(place.path), name)  # only small and capital letters change
            shown = "/".join([*place.shown.split("/")[:-1], name])
        elif os.path.isdir(path):
            raise ChangeError(f"«{shown or '.'}» là thư mục; to phải có cả tên tệp, ví dụ {'/'.join(filter(None, [shown, old_name]))}.")
        elif os.path.normcase(path) == os.path.normcase(place.path):
            raise ChangeError(f"«{place.shown}» đã ở đúng chỗ đó với tên đó.")
        else:
            raise ChangeError(f"Đã có tệp «{shown}» nên app không chuyển đè lên; chọn tên khác.")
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
    return FileChange(place.shown, path, "move", None, None, to=shown, source=place.path, stamp=stamp)


def _refuse_text(text: str, path: str) -> None:
    if MASKED.search(text):
        raise ChangeError(f"Đoạn cần ghi vào «{path}» có thông tin app đã che trước khi gửi cho model, nên app không sửa chỗ đó. "
                          "Báo sinh viên tự sửa đoạn này, hoặc chọn đoạn khác không có phần đã che.")
    if "\x00" in text:
        raise ChangeError(f"Nội dung cho «{path}» có ký tự không phải chữ.")
    if secrets_kept.text(text):
        raise ChangeError(inside.SECRET.format(path=path))


def _create(place: inside.Place, change: dict) -> FileChange:
    if place.exists:
        raise ChangeError(f"Đã có «{place.shown}»; dùng action edit để sửa.")
    content = change.get("content")
    if content is None or change.get("edits"):
        raise ChangeError(f"Tạo «{place.shown}» cần content, không dùng edits.")
    _refuse_kind(place)
    _refuse_text(content, place.shown)
    text = content.replace("\r\n", "\n")
    lines = _changed_lines("", text, [(0, 0, text)], place.shown)
    if place.shown.lower().endswith((".bat", ".cmd")):
        text = text.replace("\n", "\r\n")
    mark = codecs.BOM_UTF8 if place.shown.lower().endswith(".csv") else b""  # without it Excel misreads Vietnamese
    return FileChange(place.shown, place.path, "create", None, mark + text.encode("utf-8", "replace"), lines)


def _spliced(text: str, spans: list[tuple[int, int, str]], start: int, end: int) -> str:
    """``text[start:end]`` with the spans replaced; none of them crosses the ends."""
    parts, at = [], start
    for first, last, replacement in spans:
        parts += [text[at:first], replacement]
        at = last
    return "".join([*parts, text[at:end]])


def _edit(place: inside.Place, change: dict) -> FileChange:
    edits = change.get("edits")
    if not edits or change.get("content") is not None:
        raise ChangeError(f"Sửa «{place.shown}» cần edits, không dùng content.")
    _refuse_kind(place)
    before = reading.read_bytes(place, EDITED_BYTES)
    try:
        text, encoding = reading.decode(before)
    except (ValueError, UnicodeDecodeError):
        raise ChangeError(reading.BINARY.format(path=place.shown)) from None
    if not encoding:
        raise ChangeError(f"«{place.shown}» không ghi bằng UTF-8 nên app không sửa, để khỏi làm hỏng dấu tiếng Việt. "
                          "Sinh viên có thể mở bằng Notepad và lưu lại với mã hóa UTF-8.")
    if secrets_kept.text(text):
        raise ChangeError(inside.SECRET.format(path=place.shown))
    line_end = "\r\n" if text.count("\r\n") * 2 > text.count("\n") else "\n"
    spans = []
    for number, edit in enumerate(edits, start=1):
        old, replacement = (edit[key].replace("\r\n", "\n") for key in ("old", "new"))
        _refuse_text(old + "\n" + replacement, place.shown)
        found = list(re.finditer("\r?\n".join(map(re.escape, old.split("\n"))), text))
        if len(found) != 1:
            why = "không có trong tệp" if not found else f"có ở {len(found)} chỗ; chép thêm vài dòng quanh nó"
            raise ChangeError(f"Chỗ sửa {number} của «{place.shown}»: đoạn old {why}. Đọc lại tệp và chép nguyên văn.")
        spans.append((*found[0].span(), replacement.replace("\n", line_end)))
    spans.sort()
    if any(after[0] < before[1] for before, after in zip(spans, spans[1:])):
        raise ChangeError(f"Hai chỗ sửa của «{place.shown}» chồng lên nhau; gộp thành một.")
    new = _spliced(text, spans, 0, len(text))
    if new == text:
        raise ChangeError(f"Đề xuất không đổi gì trong «{place.shown}».")
    mark = {"utf-8-sig": codecs.BOM_UTF8, "utf-16-le": codecs.BOM_UTF16_LE, "utf-16-be": codecs.BOM_UTF16_BE}.get(encoding, b"")
    try:
        after = mark + new.encode(encoding.removesuffix("-sig"))
    except UnicodeEncodeError:
        raise ChangeError(f"Nội dung mới cho «{place.shown}» có ký tự không ghi được.") from None
    return FileChange(place.shown, place.path, "edit", before, after, _changed_lines(text, new, spans, place.shown))


def _split(text: str) -> list[str]:
    """The lines with their "\\n", counted as ``read_file`` counts them."""
    *lines, rest = text.split("\n")
    return [*(line + "\n" for line in lines), *([rest] if rest else [])]


def _codes(text: str, new: str, spans: list[tuple[int, int, str]]) -> list[tuple[str, int, int, int, int]]:
    """What became of the lines, as difflib's opcodes. Only the lines an edit touched are compared: on a whole file of
    repeated lines difflib takes minutes."""
    old = _split(text)
    offsets = [0]
    for line in old:
        offsets.append(offsets[-1] + len(line))
    codes, at_old, at_new, taken = [], 0, 0, 0
    while taken < len(spans):
        first = max(0, bisect_right(offsets, spans[taken][0], hi=len(old)) - 1)
        last, start = first, taken
        while True:  # whole lines, with every edit that touches them; joined to the next line when the "\n" went
            while taken < len(spans) and (taken == start or spans[taken][0] < offsets[last]):
                last = max(last, bisect_right(offsets, spans[taken][1] - 1, hi=len(old)))
                taken += 1
            made = _spliced(text, spans[start:taken], offsets[first], offsets[last])
            if not made or made.endswith("\n") or last == len(old):
                break
            last += 1
        codes.append(("equal", at_old, first, at_new, at_new + first - at_old))
        at_old, at_new = first, at_new + first - at_old
        made_lines = _split(made)
        codes += [(kind, a1 + at_old, a2 + at_old, b1 + at_new, b2 + at_new) for kind, a1, a2, b1, b2
                  in difflib.SequenceMatcher(None, old[first:last], made_lines, autojunk=False).get_opcodes()]
        at_old, at_new = last, at_new + len(made_lines)
    codes.append(("equal", at_old, len(old), at_new, at_new + len(old) - at_old))
    merged: list[tuple[str, int, int, int, int]] = []
    for code in codes:
        if merged and code[0] == merged[-1][0] == "equal":
            merged[-1] = ("equal", merged[-1][1], code[2], merged[-1][3], code[4])
        else:
            merged.append(code)
    return merged


def _changed_lines(old: str, new: str, spans: list[tuple[int, int, str]], path: str) -> list[dict]:
    """Every removed and added line, whole, with CONTEXT_LINES around them: {kind: same|del|add|gap, text, old, new}."""
    a, b, codes = _split(old), _split(new), _codes(old, new, spans)
    lines: list[dict] = []

    def add(kind: str, text: str, at_old: int | None, at_new: int | None) -> None:
        text = text.rstrip("\r\n")
        if kind == "same":
            text = text[:CONTEXT_CHARS] + ("…" if len(text) > CONTEXT_CHARS else "")
        elif len(text) > LINE_CHARS:
            raise ChangeError(f"Dòng cần đổi trong «{path}» dài quá {LINE_CHARS} ký tự nên không hiện đủ cho sinh viên duyệt được.")
        lines.append({"kind": kind, "text": text, "old": at_old, "new": at_new})

    for at, (kind, a1, a2, b1, b2) in enumerate(codes):
        if kind == "equal":
            keep = [row for row in range(a2 - a1) if (at > 0 and row < CONTEXT_LINES) or (at < len(codes) - 1 and row >= a2 - a1 - CONTEXT_LINES)]
            last = -1
            for row in keep:
                if row > last + 1:
                    lines.append({"kind": "gap", "text": "", "old": None, "new": None})
                add("same", a[a1 + row], a1 + row + 1, b1 + row + 1)
                last = row
            if last + 1 < a2 - a1 and at > 0:
                lines.append({"kind": "gap", "text": "", "old": None, "new": None})
            continue
        for row in range(a1, a2):
            add("del", a[row], row + 1, None)
        for row in range(b1, b2):
            add("add", b[row], None, row + 1)
    return lines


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
    stamp: str  # of the file at ``source``; a move keeps it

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
    """Which state of a file this is, without opening it (a OneDrive file stays in the cloud); None: no file there."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None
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
        put_in_place(step.source, step.target, new=not step.same_place)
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
        put_in_place(temporary, step.target, new=step.expected is None)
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
            why = f"Chưa ghi được «{step.path}»: tệp đang mở trong chương trình khác, chỉ cho đọc, hoặc thư mục không cho ghi."
            if left:
                raise HalfDone(f"{why} App chưa trả lại được: {', '.join(left)}. Đóng tệp đó rồi bấm «Hoàn tác» ở Cài đặt → "
                               "Thư mục.") from None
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
        found = {"id": uuid.uuid4().hex[:16], "at": time.time(), "folder": ready.root, "summary": ready.summary, "state": "writing", "made": [],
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
    put_in_place(temporary, path)


def _record(change_id: str) -> dict | None:
    if not re.fullmatch(r"[0-9a-f]{16}", change_id):
        return None
    try:
        found = json.loads((KEPT / change_id / RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) and found.get("id") == change_id else None


def public(found: dict) -> dict:
    """The record as the page shows it."""
    return {**{key: found[key] for key in ("id", "at", "folder", "summary", "state")},
            "files": [{key: file[key] for key in SHOWN if key in file} for file in found["files"]]}


def recent(limit: int = 20) -> list[dict]:
    """The latest sets of changes, newest first."""
    if not KEPT.is_dir():
        return []
    found = [record for record in (_record(place.name) for place in KEPT.iterdir()) if record]
    return [public(record) for record in sorted(found, key=lambda record: -record["at"])[:limit]]


def _move_back(root: Path, file: dict) -> _Move | None:
    """The step that undoes a move, whatever is in the file by now; None when the file is at its old place already."""
    old, new = inside.locate(root, file["path"]), inside.locate(root, file["to"])
    same = os.path.normcase(old.path) == os.path.normcase(new.path)
    if old.exists and (not same or old.shown.rsplit("/", 1)[-1] == file["path"].rsplit("/", 1)[-1]):
        if new.exists and not same:
            raise ChangeError(f"Chưa hoàn tác: đã có tệp khác ở «{file['path']}», nên app không ghi đè.")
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
        root = Path(found["folder"])
        refused = work_folder.refusal(root)
        if refused:
            raise ChangeError(f"Chưa hoàn tác: {refused}")
        steps = []
        for number, file in enumerate(found["files"]):
            try:
                if file["action"] == "move":
                    step = _move_back(root, file)
                    steps += [step] if step else []
                    continue
                place = inside.locate(root, file["path"])  # looked at again: a folder may have become a link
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
