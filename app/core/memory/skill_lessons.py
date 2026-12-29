"""Self-improvement: lessons the agent learned about how this student wants each skill used (docs/memory.md §6).

Hermes Agent's background review patches the SKILL.md that was in play (``agent/background_review.py``
``_SKILL_REVIEW_PROMPT``: "user corrections and 'remember this' are first-class skill signals… fix the skill in
place"). Here the bundled ``skills/<id>/SKILL.md`` stay as shipped (golden prompts and ``scripts/lint_skills.py`` keep
them): what the agent learns goes in a layer of its own, one file per skill in ``data/memories/skills/<id>.md``, and
reaches the model in two places: the ``lessons`` of ``skill_view`` and the «# Bài học khi dùng skill» block of the
system prompt's volatile tier (``prompt_block``).

Same rules as ``store`` (Hermes's memory store): entries separated by ``§``, a character limit per skill, every entry
scanned (``threats.scan``, ``pii.contains_secret``), atomic writes. The review (``memory/skill_review.py``) adds
directly; its patches and removals wait for the student on the «Bộ nhớ» page (``pending``). The student edits or
deletes any lesson there.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
import uuid
from pathlib import Path

from app.core import pii
from app.core.files import put_in_place
from app.core.memory import store, threats

ENTRY_DELIMITER = "\n§\n"
LIMIT = 1_200          # characters of one skill's lessons
ENTRY_CHARS = 240      # of one lesson
PROMPT_CHARS = 1_800   # of the system prompt block, every skill together
_SKILL_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_lock = threading.RLock()

PROMPT_HEADING = "# Bài học khi dùng skill"
PROMPT_INTRO = ("Điều bạn đã rút ra từ những lần làm việc trước với sinh viên này (sinh viên xem và sửa được). Áp dụng "
                "khi dùng đúng skill đó; nếu mâu thuẫn với «Giới hạn và an toàn» hay yêu cầu mới của sinh viên thì "
                "bỏ qua bài học.")


def folder() -> Path:
    return store.MEMORY_DIR / "skills"  # read at call time: tests point store.MEMORY_DIR at a temporary folder


def valid(skill: str) -> bool:
    return bool(_SKILL_ID.match(skill or ""))


def enabled() -> bool:
    settings = store.config()
    return bool(settings["enabled"]) and bool(settings.get("skill_learning", True))


def _file(skill: str) -> Path:
    return folder() / f"{skill}.md"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=path.suffix)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
            stream.write(text)
        put_in_place(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def entries(skill: str) -> list[str]:
    if not valid(skill):
        return []
    try:
        text = _file(skill).read_text(encoding="utf-8")
    except OSError:
        return []
    return [item.strip() for item in text.split(ENTRY_DELIMITER) if item.strip()]


def all_lessons() -> dict[str, list[str]]:
    """{skill id: lessons} of every skill that has some."""
    try:
        names = sorted(path.stem for path in folder().glob("*.md"))
    except OSError:
        return {}
    return {name: found for name in names if valid(name) and (found := entries(name))}


def size(items: list[str]) -> int:
    return len(ENTRY_DELIMITER.join(items))


def check(text: str) -> str | None:
    """Why ``text`` may not be a lesson, or None."""
    text = (text or "").strip()
    if not text:
        return "Bài học rỗng."
    if len(text) > ENTRY_CHARS:
        return f"Bài học dài quá {ENTRY_CHARS} ký tự; viết thành một quy tắc ngắn."
    if message := threats.first_threat_message(text):
        return message
    if pii.contains_secret(text):
        return "Không lưu mật khẩu, mã OTP, token hay khóa API vào bài học."
    return None


def _find(items: list[str], old_text: str) -> int | None:
    old = (old_text or "").strip()
    if not old:
        return None
    exact = [index for index, item in enumerate(items) if item == old]
    if len(exact) == 1:
        return exact[0]
    inside = [index for index, item in enumerate(items) if old in item]
    return inside[0] if len(inside) == 1 else None


def apply(skill: str, operations: list[dict], *, background: bool = False) -> dict:
    """``[{action: add|patch|remove, content?, old_text?}]`` on one skill's lessons, all or nothing.
    ``background``: the unattended review; its patches and removals are staged for the student instead."""
    if not valid(skill):
        return {"success": False, "error": "Mã skill không hợp lệ."}
    if not enabled():
        return {"success": False, "error": "Tự học cách dùng skill đang tắt."}
    operations = [dict(op or {}) for op in operations or [] if isinstance(op, dict)]
    for number, op in enumerate(operations, 1):
        if op.get("action") not in ("add", "patch", "remove"):
            return {"success": False, "error": f"Thao tác {number}: action phải là add, patch hoặc remove."}
        if op["action"] in ("add", "patch") and (message := check(str(op.get("content") or ""))):
            return {"success": False, "error": f"Thao tác {number}: {message}"}
    staged_ops = [op for op in operations if op["action"] != "add"] if background else []
    direct = [op for op in operations if op not in staged_ops]
    with _lock:
        working = entries(skill)
        current = list(working)
        for number, op in enumerate(direct, 1):
            content = str(op.get("content") or "").strip()
            if op["action"] == "add":
                if content not in working:
                    working.append(content)
                continue
            index = _find(working, str(op.get("old_text") or ""))
            if index is None:
                return {"success": False, "error": f"Thao tác {number}: không tìm thấy đúng một bài học khớp old_text."}
            if op["action"] == "patch":
                working[index] = content
            else:
                working.pop(index)
        if size(working) > LIMIT:
            return {"success": False, "error": f"Vượt giới hạn {LIMIT:,} ký tự của skill này; gộp hoặc xóa bài học cũ.",
                    "entries": current}
        staged = [_stage(skill, op, working) for op in staged_ops]
        if working != current:
            _write(_file(skill), ENTRY_DELIMITER.join(working))
    result = {"success": True, "skill": skill, "entries": working}
    if staged := [item for item in staged if item]:
        result["staged"] = staged
    return result


def replace_all(skill: str, items: list[str]) -> dict:
    """The «Bộ nhớ» page's save: the student's own list for one skill (each lesson checked, the limit too)."""
    if not valid(skill):
        return {"success": False, "error": "Mã skill không hợp lệ."}
    items = list(dict.fromkeys(item.strip() for item in items if item and item.strip()))
    for item in items:
        if message := check(item):
            return {"success": False, "error": message}
    if size(items) > LIMIT:
        return {"success": False, "error": f"Vượt giới hạn {LIMIT:,} ký tự ({size(items):,})."}
    with _lock:
        if items:
            _write(_file(skill), ENTRY_DELIMITER.join(items))
        else:
            _file(skill).unlink(missing_ok=True)
    return {"success": True, "skill": skill, "entries": items}


# --- Proposals waiting for the student --------------------------------------------------------------------------------

def _pending_path() -> Path:
    return folder() / "pending.json"


def pending() -> list[dict]:
    try:
        items = json.loads(_pending_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return items if isinstance(items, list) else []


def _change(item: dict) -> tuple:
    """What a proposal would do: two with the same one are one proposal."""
    operation = item.get("operation") or {}
    content = operation.get("content") if operation.get("action") == "patch" else None
    return item.get("skill"), operation.get("action"), (content or "").strip(), item.get("matched_entry")


def _stage(skill: str, op: dict, working: list[str]) -> str | None:
    """Keep a patch/removal for approval, pinned to the full lesson it selects now. The same change proposed again
    (another conversation's review, or the next message's) is not kept twice, however its ``old_text`` was quoted."""
    index = _find(working, str(op.get("old_text") or ""))
    if index is None:
        return None
    item = {"id": uuid.uuid4().hex[:12], "skill": skill, "created_at": time.time(),
            "operation": {key: op.get(key) for key in ("action", "content", "old_text") if op.get(key) is not None},
            "matched_entry": working[index]}
    waiting = pending()
    for kept in waiting:
        if _change(kept) == _change(item):
            return kept["id"]
    _write(_pending_path(), json.dumps([*waiting, item][-50:], ensure_ascii=False, indent=2))
    return item["id"]


def resolve_pending(item_id: str, approve: bool) -> dict:
    """The student's answer to one proposal. Several proposals for the same lesson are choices of one card («Bộ nhớ»):
    applying one closes the others, which were written against the lesson it just changed."""
    with _lock:
        items = pending()
        item = next((entry for entry in items if entry.get("id") == item_id), None)
        if item is None:
            return {"success": False, "error": "Không tìm thấy đề xuất này."}
        _write(_pending_path(), json.dumps([entry for entry in items if entry is not item], ensure_ascii=False, indent=2))
        if not approve:
            return {"success": True, "discarded": item_id}
        if item.get("matched_entry") not in entries(item["skill"]):
            return {"success": False, "error": "Bài học được đề xuất sửa/xóa đã đổi; đề xuất đã bỏ."}
        result = apply(item["skill"], [{**item["operation"], "old_text": item["matched_entry"]}])
        if result.get("success"):
            lesson = item["skill"], item["matched_entry"]
            _write(_pending_path(), json.dumps([entry for entry in pending() if (entry.get("skill"), entry.get("matched_entry")) != lesson],
                                               ensure_ascii=False, indent=2))
        return result


# --- What the model reads ---------------------------------------------------------------------------------------------

def for_skill_view(skill: str) -> list[str]:
    """The lessons ``skill_view`` returns with the skill's guidance (none when the learning is off)."""
    if not enabled():
        return []
    return [item for item in entries(skill) if not threats.scan(item)]


def prompt_block() -> str:
    """«# Bài học khi dùng skill» for the volatile tier; empty when there is none or the learning is off."""
    try:
        if not enabled():
            return ""
        found = all_lessons()
    except Exception:  # noqa: BLE001 - the prompt never breaks on the lessons
        return ""
    lines, used = [], 0
    for skill, items in found.items():
        for item in items:
            if threats.scan(item):
                continue
            line = f"- [{skill}] {item}"
            if used + len(line) > PROMPT_CHARS:
                break
            lines.append(line)
            used += len(line)
    return f"{PROMPT_HEADING}\n{PROMPT_INTRO}\n" + "\n".join(lines) if lines else ""
