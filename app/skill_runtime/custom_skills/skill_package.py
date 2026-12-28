"""Validate skill packages and read versioned skill manifests."""
from __future__ import annotations

import hashlib
import io
import re
import zipfile
from pathlib import Path, PurePosixPath

import yaml
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator


MAX_ARCHIVE = 2 * 1024 * 1024
MAX_UNCOMPRESSED = 256 * 1024
MAX_FILES = 40
MAX_REFERENCES = 30
MAX_INSTRUCTIONS = 16000  # characters of SKILL.md
SKILL_ID = re.compile(r"^[a-z][a-z0-9-]{2,49}$")
MAIN_FILES = {"SKILL.md", "skill.md", "instructions.md"}
REFERENCE_DIRS = {"examples", "requirements", "context", "tools", "scripts"}
# A document may sit in any folder of a skill (references/, themes/, …): it is only ever read as text.
DATA_SUFFIXES = {".html", ".json", ".csv"}  # templates and data
DOCUMENT_SUFFIXES = {".md", ".txt"} | DATA_SUFFIXES
# The trigger of a reference that goes with the skill whatever the question says (skill_import.py writes it).
ALWAYS = "*"
SCRIPT_NAME = re.compile(r"^[a-z][a-z0-9-]{0,39}$")
MAX_SCRIPTS = 10
# The input_schema keywords a skill may use (a small subset of JSON Schema, checked by input_errors): no "$ref" to
# fetch, no "pattern" whose regular expression could run for minutes.
SCHEMA_KEYWORDS = {"type", "properties", "required", "items", "enum", "description", "maxLength", "maxItems",
                   "minimum", "maximum", "additionalProperties"}
SCHEMA_TYPES = {"object", "array", "string", "number", "integer", "boolean", "null"}
MAX_INPUT = 16 * 1024


def schema_problem(schema, depth: int = 0) -> str | None:
    """Why ``schema`` is outside the supported subset, or None."""
    if depth > 6:
        return "lồng quá sâu"
    if not isinstance(schema, dict):
        return "phải là object"
    unknown = set(schema) - SCHEMA_KEYWORDS
    if unknown:
        return f"không hỗ trợ {sorted(unknown)[0]}"
    # Each value's type is checked here, at upload: input_errors trusts the schema, and a wrong type (``type: [object]``,
    # ``enum: 5``, ``maxLength: "x"``) used to pass and then fail with a 500 at upload or inside a chat turn.
    kind = schema.get("type")
    if not isinstance(kind, str) or kind not in SCHEMA_TYPES:
        return "thiếu type hợp lệ (một chuỗi như object, string, number)"
    properties = schema.get("properties", {})
    if not isinstance(properties, dict) or not all(isinstance(name, str) for name in properties):
        return "properties phải là object, mỗi khóa là tên thuộc tính"
    required = schema.get("required", [])
    if not isinstance(required, list) or not all(isinstance(name, str) and name in properties for name in required):
        return "required phải là danh sách tên có trong properties"
    if "enum" in schema and not isinstance(schema["enum"], list):
        return "enum phải là danh sách"
    for key in ("maxLength", "maxItems"):
        if key in schema and (isinstance(schema[key], bool) or not isinstance(schema[key], int) or schema[key] < 0):
            return f"{key} phải là số nguyên không âm"
    for key in ("minimum", "maximum"):
        if key in schema and (isinstance(schema[key], bool) or not isinstance(schema[key], (int, float))):
            return f"{key} phải là số"
    if "description" in schema and not isinstance(schema["description"], str):
        return "description phải là chuỗi"
    if "additionalProperties" in schema and not isinstance(schema["additionalProperties"], bool):
        return "additionalProperties chỉ nhận true hoặc false"
    for child in properties.values():
        problem = schema_problem(child, depth + 1)
        if problem:
            return problem
    if "items" in schema:
        return schema_problem(schema["items"], depth + 1)
    return None


def input_errors(value, schema, where: str = "input") -> list[str]:
    """Where ``value`` breaks ``schema`` (the subset above); empty when it fits."""
    kind = schema.get("type")
    checks = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}
    if kind in checks and not isinstance(value, checks[kind]) or kind == "boolean" and not isinstance(value, bool):
        return [f"{where}: cần {kind}"]
    if kind in {"number", "integer"} and (isinstance(value, bool) or not isinstance(value, (int, float))
                                          or kind == "integer" and not isinstance(value, int)):
        return [f"{where}: cần {kind}"]
    errors = []
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{where}: ngoài các giá trị cho phép")
    if kind == "string" and len(value) > schema.get("maxLength", MAX_INPUT):
        errors.append(f"{where}: quá dài")
    if kind in {"number", "integer"}:
        if "minimum" in schema and value < schema["minimum"] or "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{where}: ngoài khoảng cho phép")
    if kind == "array":
        if len(value) > schema.get("maxItems", 1000):
            errors.append(f"{where}: quá nhiều phần tử")
        if "items" in schema:
            for index, item in enumerate(value[:1000]):
                errors += input_errors(item, schema["items"], f"{where}[{index}]")
    if kind == "object":
        properties = schema.get("properties") or {}
        errors += [f"{where}.{name}: bắt buộc" for name in schema.get("required") or [] if name not in value]
        if schema.get("additionalProperties") is False:
            errors += [f"{where}.{name}: không có trong lược đồ" for name in value if name not in properties]
        for name, child in properties.items():
            if name in value:
                errors += input_errors(value[name], child, f"{where}.{name}")
    return errors[:20]
TEXT_SUFFIXES = {".md", ".txt", ".json", ".yaml", ".yml", ".py"}
class SkillReference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str
    when: list[str] = Field(min_length=1, max_length=20)


class SkillScript(BaseModel):
    """A script of the skill (docs/user_skill_script_sandbox.md): runs in the WebAssembly sandbox after the student
    allows that one run."""
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=40)
    entry: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=300)
    input_schema: dict = Field(default_factory=lambda: {"type": "object"})
    timeout_seconds: int = Field(default=10, ge=1, le=30)
    # A command-line script (``python scripts/x.py data.csv --format json``), as shared skills have: called with
    # arguments, files and stdin (script_runs.CLI_SCHEMA) instead of /work/input.json. ``usage`` tells the model its options.
    cli: bool = False
    usage: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def validate_script(self):
        if not SCRIPT_NAME.fullmatch(self.name):
            raise ValueError("Tên script chỉ gồm chữ thường, số và dấu gạch ngang.")
        if not (self.entry.startswith("scripts/") and self.entry.endswith(".py") and safe_path(self.entry)):
            raise ValueError("entry của script phải là tệp .py trong scripts/.")
        if self.cli and self.input_schema != {"type": "object"}:
            raise ValueError(f"Script {self.name} có cli: true thì không khai báo input_schema.")
        try:
            problem = schema_problem(self.input_schema)
        except (TypeError, AttributeError, RecursionError):  # a shape schema_problem did not foresee: refused, not 500
            problem = "không đọc được lược đồ"
        if problem or self.input_schema.get("type") != "object":
            raise ValueError(f"input_schema của {self.name}: {problem or 'phải có type object'}.")
        return self


class SkillManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=3, max_length=50)
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=500)
    capabilities: list[str] = Field(default_factory=list, max_length=10)
    tools: list[str] = Field(default_factory=list, max_length=0)
    data_scopes: list[str] = Field(default_factory=list, max_length=0)
    requires_confirmation: bool = False
    publisher: str = Field(default="local", max_length=100)
    activation: list[str] = Field(default_factory=list, max_length=20)
    references: list[SkillReference] = Field(default_factory=list, max_length=MAX_REFERENCES)
    scripts: list[SkillScript] = Field(default_factory=list, max_length=MAX_SCRIPTS)
    # Written by the app for a shared skill without skill.yaml (skill_import.py): made for another agent, and the files
    # of its folder that were left out.
    standard: bool = False
    skipped: list[str] = Field(default_factory=list, max_length=60)
    unrunnable: list[str] = Field(default_factory=list, max_length=60)  # its scripts the sandbox cannot run, and why

    @model_validator(mode="after")
    def validate_skill(self):
        if not SKILL_ID.fullmatch(self.id):
            raise ValueError("id chỉ gồm chữ thường, số và dấu gạch ngang.")
        if self.capabilities not in (["advisory"], ["advisory", "script"]):
            raise ValueError("capabilities chỉ được là [advisory] hoặc [advisory, script].")
        if ("script" in self.capabilities) != bool(self.scripts):
            raise ValueError("Skill có scripts thì khai báo capability script, và ngược lại.")
        if len({script.name for script in self.scripts}) != len(self.scripts):
            raise ValueError("Hai script trùng tên.")
        if self.requires_confirmation:
            # An advisory skill only writes text; nothing would ask for this confirmation (skills review #61).
            raise ValueError("Skill tư vấn không có thao tác cần xác nhận; bỏ requires_confirmation hoặc để false.")
        return self


# Names Windows treats as devices whatever the extension ("nul.md" is NUL), compared without case (plan item U3).
WINDOWS_DEVICES = frozenset({"CON", "PRN", "AUX", "NUL", *(f"{kind}{digit}" for kind in ("COM", "LPT") for digit in
                                                          "123456789¹²³")})


def windows_unsafe(part: str) -> bool:
    """A device name, or a name Windows silently changes (a trailing space or dot is dropped)."""
    return part.split(".")[0].strip().upper() in WINDOWS_DEVICES or part.endswith((" ", "."))


def safe_path(name: str) -> bool:
    path = PurePosixPath(name)
    if not name or name.startswith(("/", "\\")) or "\\" in name or ":" in name:
        return False
    if any(part in {"", ".", ".."} or part.startswith(".") or windows_unsafe(part) for part in path.parts):
        return False
    if name == "skill.yaml" or name in MAIN_FILES:
        return True
    return (path.suffix.lower() in DOCUMENT_SUFFIXES or
            len(path.parts) >= 2 and path.parts[0] in REFERENCE_DIRS and path.suffix.lower() in TEXT_SUFFIXES)


def _reserved_ids() -> frozenset[str]:
    from app.skill_runtime.custom_skills.skills import reserved_skill_ids  # lazy: skills imports this module

    return reserved_skill_ids()


def _declared_files(archive: zipfile.ZipFile, members: dict[str, zipfile.ZipInfo]) -> dict[str, bytes]:
    """The files of a package made for the app (it has a skill.yaml): any file outside the rules refuses it."""
    if len(members) > MAX_FILES:
        raise ValueError("Gói skill có quá nhiều tệp hoặc đang rỗng.")
    if len({name.casefold() for name in members}) != len(members):
        raise ValueError("Gói có hai tệp chỉ khác nhau chữ hoa/thường; trên Windows chúng ghi đè lên nhau.")
    if len(members.keys() & MAIN_FILES) != 1:
        raise ValueError("Gói cần skill.yaml và đúng một tệp SKILL.md hoặc skill.md.")
    if not all(safe_path(name) for name in members):
        raise ValueError("Có tên tệp hoặc thư mục không được hỗ trợ trong gói skill.")
    if any(member.flag_bits & 1 or (member.external_attr >> 16) & 0o170000 == 0o120000 or
           member.file_size > MAX_UNCOMPRESSED for member in members.values()):
        raise ValueError("Gói skill có tệp mã hóa, liên kết hoặc quá lớn.")
    if sum(member.file_size for member in members.values()) > MAX_UNCOMPRESSED:
        raise ValueError("Nội dung skill vượt quá 256 KB.")
    return {name: archive.read(member) for name, member in members.items()}


def parse_skill(data: bytes, markdown: bool = False) -> tuple[SkillManifest, dict[str, bytes]]:
    """The manifest and files of an upload: a ZIP with a skill.yaml, a shared skill's ZIP without one, or (``markdown``)
    a SKILL.md on its own. The last two get a skill.yaml here (skill_import.py)."""
    from app.skill_runtime.custom_skills import skill_import  # lazy: it uses this module's rules

    try:
        if markdown:
            files = skill_import.markdown_files(data)
        else:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                members = skill_import.skill_members(archive.infolist())
                files = (_declared_files if "skill.yaml" in members else skill_import.standard_files)(archive, members)
        main = files.keys() & MAIN_FILES
        for name, content in files.items():
            text = content.decode("utf-8-sig")
            if "\x00" in text:
                raise ValueError(f"{name} chứa dữ liệu không hợp lệ.")
        raw = yaml.safe_load(files["skill.yaml"].decode("utf-8-sig"))
        if not isinstance(raw, dict):
            raise ValueError("skill.yaml phải là object YAML.")
        manifest = SkillManifest.model_validate(raw)
        if manifest.id in _reserved_ids():
            raise ValueError("ID này được BK-Agent dành riêng cho skill tích hợp.")
        instructions = files[next(iter(main))].decode("utf-8-sig").strip()
        if not instructions or len(instructions) > MAX_INSTRUCTIONS:
            raise ValueError("Tệp hướng dẫn không được rỗng hoặc vượt 16.000 ký tự"
                             + (f" (tệp này dài {len(instructions):,} ký tự).".replace(",", ".") if instructions else "."))
        for reference in manifest.references:
            if reference.path not in files or not safe_path(reference.path):
                raise ValueError(f"Thiếu tệp tham chiếu {reference.path}.")
            if reference.path.startswith(("tools/", "scripts/")):
                raise ValueError("Mã tool hay script không được nạp vào prompt như tài liệu tham chiếu.")
            if any(not trigger.strip() or len(trigger) > 80 for trigger in reference.when):
                raise ValueError("Điều kiện nạp tài liệu không hợp lệ.")
        for script in manifest.scripts:
            if script.entry not in files:
                raise ValueError(f"Thiếu tệp script {script.entry}.")
        if any(name.startswith("scripts/") for name in files) and not manifest.scripts:
            raise ValueError("Gói có thư mục scripts/ nhưng skill.yaml không khai báo script nào.")
        return manifest, files
    except zipfile.BadZipFile:
        raise HTTPException(422, "Tệp này không phải ZIP hoặc đã hỏng.") from None
    except (UnicodeError, yaml.YAMLError, ValueError, KeyError, ValidationError) as exc:
        raise HTTPException(422, str(exc)[:500]) from None
    except (TypeError, AttributeError):  # a manifest value of an unexpected shape: the normal refusal, not a 500
        raise HTTPException(422, "skill.yaml có giá trị sai kiểu.") from None


def read_manifest(folder: Path) -> SkillManifest | None:
    try:
        raw = yaml.safe_load((folder / "skill.yaml").read_text(encoding="utf-8"))
        manifest = SkillManifest.model_validate(raw)
        legacy_layout = folder.name == manifest.id
        versioned_layout = folder.parent.name == "versions" and folder.parent.parent.name == manifest.id
        if not (legacy_layout or versioned_layout) or not any((folder / name).is_file() for name in MAIN_FILES):
            return None
        return manifest
    except (OSError, ValueError, yaml.YAMLError, ValidationError):
        return None


def _version_tuple(value: str) -> tuple[int, int, int]:
    return tuple(int(part) for part in value.split("."))


def content_hash(files: dict[str, bytes]) -> str:
    """The one package hash, over POSIX names sorted as strings. Upload and publish used two orders: sorting
    Path objects ignores case on Windows, so a package with "SKILL.md" and a reference folder never matched its own
    upload hash and could not be published (skills review #16)."""
    digest = hashlib.sha256()
    for name in sorted(files):
        digest.update(name.encode("utf-8") + b"\0" + files[name])
    return digest.hexdigest()


def _folder_hash(folder: Path) -> str:
    return content_hash({path.relative_to(folder).as_posix(): path.read_bytes()
                         for path in folder.rglob("*") if path.is_file() and not path.is_symlink()})
