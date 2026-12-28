"""A skill in the public Agent Skills form (a folder with SKILL.md and no skill.yaml, as shared on GitHub), turned into
the app's own package at upload (owner, 2026-12-28).

What the app writes is a skill.yaml, stored next to SKILL.md: id, name and description from SKILL.md's own heading, and
the documents of the folder (.md, .txt, .html, .json, .csv) as references. Everything after that is the ordinary path of an upload: the student
reviews it, publishes it, and can turn it off. Its Python scripts that the sandbox can run (script_scan.py) are declared
there as command-line scripts (``cli: true``), so each run still waits for its own card; the others are named with the
reason in ``unrunnable``, and every file left out in ``skipped``. The review shows both.
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import replace
from pathlib import PurePosixPath

import yaml

from app.core.routing_text import fold
from app.skill_runtime.custom_skills import script_scan
from app.skill_runtime.custom_skills.skill_package import (
    ALWAYS, DATA_SUFFIXES, DOCUMENT_SUFFIXES, MAX_FILES, MAX_REFERENCES, MAX_SCRIPTS, MAX_UNCOMPRESSED, safe_path,
)

MAX_MEMBERS = 2000
MAX_NAME = 150          # a longer path may not fit in Windows' 260 characters under user_skills/
MAX_SKIPPED = 50        # names kept in skill.yaml; the rest are counted
MANIFEST_ROOM = 40 * 1024  # of MAX_UNCOMPRESSED, for the skill.yaml written here
STANDARD_MAIN = ("SKILL.md", "skill.md")
_HEADING = re.compile(r"---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", re.DOTALL)
# Documents about the package, not for the model.
_ABOUT = re.compile(r"(?i)^(licen[cs]e|readme|changelog|notice|copying|authors|contributing|requirements)\b")

# Settings of the skill's programs, which do not run here.
_PROGRAM_FILES = {"package.json", "package-lock.json", "tsconfig.json"}
_OTHER_CODE = {".sh", ".bash", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".ps1", ".bat"}
SCRIPT_SECONDS = 30  # the most a script may ask for: a shared skill never says how long its scripts take


def skill_members(infos: list[zipfile.ZipInfo]) -> dict[str, zipfile.ZipInfo]:
    """The files of the one skill in an archive, named from the skill's own folder.

    A shared ZIP usually wraps the skill in a folder (GitHub, the app's own «Tải về»); that wrapper is dropped, and so is
    what lies outside it."""
    members = [info for info in infos if not info.is_dir()]
    if not members or len(members) > MAX_MEMBERS:
        raise ValueError("Gói skill có quá nhiều tệp hoặc đang rỗng.")
    if any(info.filename.startswith(("/", "\\")) or ":" in info.filename or ".." in PurePosixPath(info.filename).parts
           for info in members):
        raise ValueError("Có tên tệp trỏ ra ngoài gói skill.")
    members = [info for info in members if PurePosixPath(info.filename).parts[0] != "__MACOSX"
               and PurePosixPath(info.filename).name not in {".DS_Store", "Thumbs.db"}]
    anchors = [PurePosixPath(info.filename) for info in members
               if PurePosixPath(info.filename).name in {"skill.yaml", *STANDARD_MAIN}]
    if not anchors:
        raise ValueError("Không thấy tệp SKILL.md trong gói.")
    depth = min(len(path.parts) for path in anchors)
    roots = sorted({path.parent for path in anchors if len(path.parts) == depth})
    if len(roots) > 1:
        names = ", ".join(root.name for root in roots[:5]) + ("…" if len(roots) > 5 else "")
        raise ValueError(f"Gói có {len(roots)} skill ({names}). Hãy nén riêng thư mục của từng skill rồi thêm từng cái.")
    prefix = "" if roots[0] == PurePosixPath(".") else f"{roots[0]}/"
    inside = [info for info in members if info.filename.startswith(prefix)]
    named = {info.filename[len(prefix):]: info for info in inside}
    if len(named) != len(inside):
        raise ValueError("Gói có hai tệp trùng tên.")
    return named


def heading(text: str) -> dict:
    """The YAML heading of a SKILL.md; ValueError when it lacks the name or description every shared skill has."""
    match = _HEADING.match(text)
    try:
        front = yaml.safe_load(match[1]) if match else None
    except yaml.YAMLError:
        front = None
    if not isinstance(front, dict) or not all(isinstance(front.get(key), str) and front[key].strip()
                                              for key in ("name", "description")):
        raise ValueError("Phần đầu SKILL.md cần có name và description (giữa hai dòng ---).")
    return front


def _version(front: dict) -> str:
    """The version the author declares, as three numbers; 1.0.0 when there is none (upload raises it when taken)."""
    metadata = front.get("metadata") if isinstance(front.get("metadata"), dict) else {}
    declared = re.fullmatch(r"v?(\d{1,6})\.(\d{1,6})(?:\.(\d{1,6}))?", str(metadata.get("version") or front.get("version") or ""))
    return ".".join(str(int(part or 0)) for part in declared.groups()) if declared else "1.0.0"


def _mentioned(name: str, text: str) -> int | None:
    """Where SKILL.md points to a document: by its path or file name, else by its folder on its own ("themes/", not the
    start of another file's path); None when it never does."""
    places = [place for place in (text.find(name), text.find(PurePosixPath(name).name)) if place >= 0]
    if places:
        return min(places)
    folder = re.search(rf"(?<![\w/-]){re.escape(PurePosixPath(name).parts[0])}/(?![\w.*-])", text) if "/" in name else None
    return len(text) + folder.start() if folder else None


def _references(documents: list[str], text: str) -> list[dict]:
    """References for the documents: one SKILL.md points to always goes with it (its own words say when to read it,
    and the model cannot open files here), another only when the question has its name."""
    references = []
    for name in documents:
        stem = PurePosixPath(name).stem
        if "/" not in name and _ABOUT.match(stem) or not stem.strip() or name.startswith("scripts/"):
            continue
        words = list(dict.fromkeys([stem[:80], re.sub(r"[-_.]+", " ", stem).strip()[:80] or stem[:80]]))
        references.append({"path": name, "when": words + ([ALWAYS] if _mentioned(name, text) is not None else [])})
    return references[:MAX_REFERENCES]


def _document(archive: zipfile.ZipFile, info: zipfile.ZipInfo) -> bytes | None:
    """The bytes of a plain UTF-8 text member, or None."""
    if info.flag_bits & 1 or (info.external_attr >> 16) & 0o170000 == 0o120000 or info.file_size > MAX_UNCOMPRESSED:
        return None
    content = archive.read(info)
    try:
        return None if "\x00" in content.decode("utf-8-sig") else content
    except UnicodeError:
        return None


def _scripts(archive: zipfile.ZipFile, members: dict[str, zipfile.ZipInfo], text: str) -> list[script_scan.Script]:
    """The package's scripts, those SKILL.md names first; one past ``MAX_SCRIPTS`` is one that cannot run."""
    sources = {}
    for name, info in members.items():
        if name.startswith("scripts/") and name.lower().endswith(".py") and safe_path(name) and len(name) <= MAX_NAME:
            content = _document(archive, info)
            if content is not None:
                sources[name] = content.decode("utf-8-sig")
    found = script_scan.scan(sources, text)
    found.sort(key=lambda script: (_mentioned(script.path, text) is None, _mentioned(script.path, text) or 0, script.path))
    runnable = [script.path for script in found if script.problem is None]
    return [replace(script, problem=f"app chỉ nhận {MAX_SCRIPTS} script một skill") if script.path in runnable[MAX_SCRIPTS:]
            else script for script in found]


def _declared(scripts: list[script_scan.Script]) -> list[dict]:
    """The ``scripts`` of the skill.yaml: a name the model calls each by, its file, what it does and its options."""
    declared, names = [], set()
    for script in scripts:
        base = re.sub(r"[^a-z0-9]+", "-", fold(PurePosixPath(script.path).stem)).strip("-") or "script"
        base = (base if base[0].isalpha() else f"script-{base}")[:36].rstrip("-")
        name = next(name for name in [base, *(f"{base}-{number}" for number in range(2, MAX_SCRIPTS + 2))] if name not in names)
        names.add(name)
        declared.append({"name": name, "entry": script.path, "description": script.description, "cli": True,
                         "usage": script.usage, "timeout_seconds": SCRIPT_SECONDS})
    return declared


def standard_files(archive: zipfile.ZipFile, members: dict[str, zipfile.ZipInfo]) -> dict[str, bytes]:
    """SKILL.md, the documents the app can use, and the skill.yaml written for them. A file it cannot use never refuses
    the skill, whose folder was made for another agent: it is left out and named."""
    main = next(name for name in STANDARD_MAIN if name in members)
    instructions = _document(archive, members[main])
    if instructions is None:
        raise ValueError(f"Không đọc được {main}: cần tệp văn bản UTF-8, không đặt mật khẩu, tối đa 256 KB.")
    text = instructions.decode("utf-8-sig").replace("\r\n", "\n")

    scripts = _scripts(archive, members, text)
    code = {path for script in scripts if script.problem is None for path in (script.path, *script.needs)}

    def order(name: str) -> tuple:
        """What SKILL.md points to first, and prose before data: long data must not take the room of the guidance."""
        place = _mentioned(name, text)
        return (place is None, PurePosixPath(name).suffix.lower() in DATA_SUFFIXES, place or 0, name)

    files, skipped = {main: instructions}, []
    room = MAX_UNCOMPRESSED - MANIFEST_ROOM - len(instructions)
    taken = {main.casefold(), "skill.yaml", "instructions.md"}  # a second main file would make the package ambiguous
    for name in sorted((name for name in members if name != main), key=order):
        # Next to scripts that run, their data stays too; of a skill without one, nothing of scripts/ does.
        usable = ((name in code or PurePosixPath(name).suffix.lower() in DOCUMENT_SUFFIXES)
                  and (bool(code) or not name.startswith("scripts/")) and not name.startswith("tools/")
                  and safe_path(name) and len(name) <= MAX_NAME
                  and PurePosixPath(name).name.lower() not in _PROGRAM_FILES
                  and name.casefold() not in taken and len(files) < MAX_FILES - 1 and members[name].file_size <= room)
        content = _document(archive, members[name]) if usable else None
        if content is None:
            skipped.append(name)
            continue
        taken.add(name.casefold())
        files[name] = content
        room -= len(content)
    scripts = [replace(script, problem="mã của nó không vừa 256 KB của gói")
               if script.problem is None and not {script.path, *script.needs} <= files.keys() else script for script in scripts]
    runnable = [script for script in scripts if script.problem is None]
    kept_code = {path for script in runnable for path in (script.path, *script.needs)}
    for name in [name for name in files if name.startswith("scripts/")
                 and (not runnable or name.endswith(".py") and name not in kept_code)]:
        skipped.append(name)
        del files[name]
    problems = {script.path: script.problem for script in scripts if script.problem}
    problems.update({name: "sandbox chỉ chạy Python" for name in skipped
                     if name.startswith("scripts/") and PurePosixPath(name).suffix.lower() in _OTHER_CODE})
    return with_manifest(files, text, sorted(name for name in skipped if name not in problems), runnable, problems)


def _capped(lines: list[str], what: str) -> list[str]:
    more = len(lines) - MAX_SKIPPED
    return [line[:200] for line in lines[:MAX_SKIPPED]] + ([f"… và {more} {what} khác"] if more > 0 else [])


def with_manifest(files: dict[str, bytes], text: str, skipped: list[str], scripts: list[script_scan.Script] = (),
                  problems: dict[str, str] | None = None) -> dict[str, bytes]:
    """``files`` with the skill.yaml the app writes from SKILL.md's heading."""
    front = heading(text)
    metadata = front.get("metadata") if isinstance(front.get("metadata"), dict) else {}
    skill_id = re.sub(r"[^a-z0-9]+", "-", fold(front["name"])).strip("-")[:50].rstrip("-")
    if not re.fullmatch(r"[a-z][a-z0-9-]{2,49}", skill_id):
        raise ValueError("name trong SKILL.md cần ít nhất 3 ký tự và bắt đầu bằng chữ cái.")
    description = " ".join(front["description"].split())
    manifest = {
        "id": skill_id, "version": _version(front), "name": " ".join(front["name"].split())[:100],
        "description": description if len(description) <= 500 else description[:499].rstrip() + "…",
        "publisher": " ".join(str(metadata.get("author") or front.get("author") or "không khai báo").split())[:100],
        "capabilities": ["advisory", "script"] if scripts else ["advisory"], "standard": True,
        **({"scripts": _declared(scripts)} if scripts else {}),
        "references": _references([name for name in files if name not in STANDARD_MAIN], text),
        "skipped": _capped(skipped, "tệp"),
        "unrunnable": _capped([f"{name}: {problem}" for name, problem in sorted((problems or {}).items())], "script"),
    }
    return {**files, "skill.yaml": yaml.safe_dump(manifest, allow_unicode=True, sort_keys=False).encode("utf-8")}


def markdown_files(data: bytes) -> dict[str, bytes]:
    """The package of one SKILL.md uploaded on its own."""
    try:
        text = data.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeError:
        raise ValueError("Tệp SKILL.md phải là văn bản UTF-8.") from None
    return with_manifest({"SKILL.md": data}, text, [])


def with_version(files: dict[str, bytes], version: str) -> dict[str, bytes]:
    """The same converted package under another version: shared skills rarely raise theirs."""
    manifest = {**yaml.safe_load(files["skill.yaml"].decode("utf-8")), "version": version}
    return {**files, "skill.yaml": yaml.safe_dump(manifest, allow_unicode=True, sort_keys=False).encode("utf-8")}
