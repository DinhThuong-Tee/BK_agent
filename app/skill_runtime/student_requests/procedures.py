"""Ban Đào tạo procedures table and the form/email templates defined on top of it.

Recipients, subject tags, submission places and official form links are read from the verified copy of the
Ban Đào tạo procedures article (`PROCEDURES_FILE`), never written into code. `TEMPLATES_FILE` only picks a row
of that table and lists the fields a student fills in, so a new procedure is a new YAML block, not new code.
When the table lacks what a template needs, the template says so instead of falling back to a guessed address.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

from app.core.routing_text import fold
from app.core.paths import CORPUS, PROGRAM

logger = logging.getLogger(__name__)

PROCEDURES_FILE = CORPUS / "data" / "corpus_updates" / "hd-thu-tuc-ban-dao-tao-2026" / "hd-thu-tuc-ban-dao-tao-2026__17_don_vi_lien_he.md"
TEMPLATES_FILE = PROGRAM / "config" / "student_request_templates.yaml"
OFFICE = "Ban Đào tạo"
SUBMISSIONS = {"email", "in_person", "form", "guide"}  # guide: no draft, only the table's link and note
# Corpus bookkeeping that must never reach a student (archive note ids, chunk files, verification labels).
INTERNAL_CODE = re.compile(r"\bS\d{3}\b|\bkb_\w+|THAM[_ ]KHAO|DA_DOI_CHIEU|\b(?:qd\d+|hd|tb|tk)-[a-z0-9-]+-\d{4}\b")

_ROW = re.compile(r"^\|\s*(\d{2})\.\s*\|")
_TAG = re.compile(r"\[([^\]\n]+)\]")
_EMAIL = re.compile(r"\b[\w.+-]+@hust\.edu\.vn\b", re.I)
_LINK = re.compile(r"\((https://[^\s)]+)\)")
_STAFF = re.compile(r"chuyên viên(?: tiếp nhận)?:?\s+", re.I)
_IN_PERSON = re.compile(r"\bnộp\b(?:(?!không)[^.])*?\btrực tiếp\b", re.I)


class ProcedureDataError(ValueError):
    """The procedures table or a template definition cannot provide what a template needs."""


@dataclass(frozen=True)
class Link:
    label: str
    url: str


@dataclass(frozen=True)
class Procedure:
    number: str
    name: str
    tags: tuple[str, ...]
    emails: tuple[str, ...]
    form_links: tuple[Link, ...]
    other_links: tuple[Link, ...]
    note: str
    submit_at: str
    staff: str


@dataclass(frozen=True)
class ProcedureTable:
    title: str
    url: str
    procedures: tuple[Procedure, ...]

    def find(self, *, tag: str | None = None, name: str | None = None) -> Procedure:
        """Look a row up by its subject tag or by the start of its name (row numbers change between edits)."""
        if bool(tag) == bool(name):
            raise ProcedureDataError("Mỗi mẫu cần đúng một cách tìm dòng: tag hoặc name.")
        if tag:
            matches = [item for item in self.procedures if tag in item.tags]
            wanted = f"[{tag}]"
        else:
            key = _key(name)
            matches = [item for item in self.procedures if _key(item.name).startswith(key)]
            wanted = f"«{name}»"
        if not matches:
            raise ProcedureDataError(f"Bảng thủ tục của {OFFICE} không còn mục {wanted}.")
        if len(matches) > 1:
            raise ProcedureDataError(f"Bảng thủ tục của {OFFICE} có nhiều mục khớp {wanted}.")
        return matches[0]


def _key(text: str) -> str:
    return re.sub(r"\s+", " ", fold(text)).strip()


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip(" .;:-")


def _links(cell: str) -> tuple[list[Link], str]:
    """Links written as `label tại đây (https://…)`, and the cell text with those phrases removed."""
    links, kept, start = [], [], 0
    for match in _LINK.finditer(cell):
        before = cell[start:match.start()].rstrip(" .")  # "…tại đây. (https://…)" keeps its label
        cut = max(before.rfind(". "), before.rfind(")"), before.rfind("\n"))
        label = before[cut + 1:]
        kept.append(before[:cut + 1])
        links.append(Link(_clean(label) or "Mở liên kết", match.group(1)))
        start = match.end()
    kept.append(cell[start:])
    return links, "".join(kept)


def _staff(text: str) -> str:
    """'Chuyên viên Nguyễn Kim Huệ (…)' -> 'Nguyễn Kim Huệ'; empty when the row names nobody."""
    match = _STAFF.search(text)
    if not match:
        return ""
    words = []
    for raw in text[match.end():].split():
        word = raw.strip(",.;:()")
        if not word or raw[0] == "(" or not word[0].isupper() or len(words) == 5:
            break
        words.append(word)
        if raw[-1] in ",.;:)":
            break  # the name ends here: "(gặp chuyên viên Trần Thị Hạnh). Địa chỉ…"
    return " ".join(words) if len(words) >= 2 else ""


def _procedure(number: str, cells: list[str]) -> Procedure:
    name, category, contact, form = cells
    tags = tuple(tag.strip() for tag in _TAG.findall(category))
    category_links, category_text = _links(_TAG.sub("", category))
    contact_links, contact_text = _links(contact)
    form_links, form_text = _links(form)
    is_form = lambda link: "đơn" in link.label.lower() or link.label.lower().startswith("tải")
    official = [link for link in form_links if is_form(link)]
    official += [link for link in category_links + contact_links if "mẫu đơn" in link.label.lower()]
    others = [link for link in category_links + contact_links + form_links if link not in official]
    note = _clean(" ".join(part for part in (category_text, contact_text, form_text) if _clean(part)))
    if not _clean(_EMAIL.sub("", note)):
        note = ""  # the cell only repeats the address shown as recipient
    # "Nộp đơn trực tiếp tại…", not "không nhận đơn trực tiếp" / "không tiếp nhận trực tiếp".
    submit_at = next((_clean(part) for part in (category_text, contact_text) if _IN_PERSON.search(part)), "")
    if submit_at and note.startswith(submit_at):
        note = _clean(note[len(submit_at):])  # shown separately as the place to submit
    return Procedure(
        number=number, name=_clean(name), tags=tags,
        emails=tuple(dict.fromkeys(address.lower() for address in _EMAIL.findall(contact))),
        form_links=tuple(official), other_links=tuple(others), note=note, submit_at=submit_at,
        staff=_staff(contact),
    )


def parse_table(text: str) -> ProcedureTable:
    if not text.startswith("---"):
        raise ProcedureDataError("Bảng thủ tục thiếu phần thông tin văn bản.")
    try:
        _, header, body = text.split("---", 2)
        meta = yaml.safe_load(header) or {}
    except (ValueError, yaml.YAMLError):  # review F053: a broken header is a data problem, not a 500
        raise ProcedureDataError("Phần thông tin văn bản của bảng thủ tục bị lỗi cú pháp.") from None
    if not isinstance(meta, dict):
        raise ProcedureDataError("Phần thông tin văn bản của bảng thủ tục bị lỗi cú pháp.")
    url = str(meta.get("source_url") or "")
    host = urlsplit(url).hostname or ""
    if str(meta.get("verification", "")).upper() in {"", "THAM_KHAO"} or not (host == "hust.edu.vn" or host.endswith(".hust.edu.vn")):
        raise ProcedureDataError("Bảng thủ tục chưa phải văn bản đã đối chiếu trên trang hust.edu.vn.")
    rows: dict[str, Procedure] = {}
    for line in body.splitlines():
        match = _ROW.match(line)
        if not match:
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 5:
            raise ProcedureDataError(f"Dòng {match.group(1)} của bảng thủ tục không đủ 5 cột.")
        rows[match.group(1)] = _procedure(match.group(1), cells[1:])
    if not rows:
        raise ProcedureDataError("Không đọc được dòng nào trong bảng thủ tục.")
    return ProcedureTable(title=_clean(str(meta.get("title", ""))) or "Hướng dẫn thủ tục của Ban Đào tạo",
                          url=url, procedures=tuple(rows.values()))


_cache: dict[str, tuple[float, Any]] = {}


def _cached(path: Path, parse):
    key = f"{parse.__name__}:{path}"
    try:
        stamp = path.stat().st_mtime
    except OSError as error:
        raise ProcedureDataError(f"Không đọc được {path.name}.") from error
    hit = _cache.get(key)
    if hit and hit[0] == stamp:
        return hit[1]
    value = parse(path.read_text(encoding="utf-8"))
    _cache[key] = (stamp, value)
    return value


def load_table(path: Path | None = None) -> ProcedureTable:
    return _cached(path or PROCEDURES_FILE, parse_table)


def parse_config(text: str) -> dict[str, Any]:
    try:
        config = yaml.safe_load(text) or {}
    except yaml.YAMLError as error:  # plan item D3: a broken file is a data problem, not a crash
        mark = getattr(error, "problem_mark", None)
        where = f" (dòng {mark.line + 1})" if mark is not None else ""
        raise ProcedureDataError(f"Tệp cấu hình mẫu đơn bị lỗi cú pháp{where}.") from None
    if not isinstance(config, dict):
        raise ProcedureDataError("Tệp cấu hình mẫu đơn không đúng cấu trúc.")
    catalog, entries = config.get("fields") or {}, config.get("templates") or []
    leaked = INTERNAL_CODE.search(text.split("\nfields:", 1)[-1])
    if leaked:
        raise ProcedureDataError(f"Cấu hình mẫu chứa mã nội bộ «{leaked.group(0)}».")
    # Shapes first (skills review 2026-12-08): an entry that is not a mapping, or has no title, raised AttributeError /
    # KeyError, a 500 on every form request instead of the data problem the card explains.
    if not isinstance(catalog, dict) or not isinstance(entries, list):
        raise ProcedureDataError("Tệp cấu hình mẫu đơn không đúng cấu trúc (fields phải là bảng, templates là danh sách).")
    seen = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ProcedureDataError(f"Mỗi mẫu đơn phải là một bảng khóa–giá trị, không phải {type(entry).__name__}.")
        if not isinstance(entry.get("title"), str) or not entry["title"].strip():
            raise ProcedureDataError(f"Mẫu {entry.get('id')!r} thiếu tiêu đề (title).")
        if not isinstance(entry.get("fields") or [], list) or not isinstance(entry.get("keywords") or [], list):
            raise ProcedureDataError(f"Mẫu {entry.get('id')!r}: fields và keywords phải là danh sách.")
        if entry.get("id") in seen or not re.fullmatch(r"[a-z_]{2,40}", str(entry.get("id", ""))):
            raise ProcedureDataError(f"Mã mẫu không hợp lệ hoặc trùng: {entry.get('id')!r}.")
        seen.add(entry["id"])
        if entry.get("submission") not in SUBMISSIONS:
            raise ProcedureDataError(f"Mẫu {entry['id']}: submission phải là một trong {sorted(SUBMISSIONS)}.")
        unknown = set(entry.get("fields") or []) - set(catalog)
        if unknown or bool(entry.get("fields")) == (entry["submission"] == "guide"):
            raise ProcedureDataError(f"Mẫu {entry['id']}: trường không có trong danh mục: {sorted(unknown)}.")
        for pattern in entry.get("keywords") or []:
            try:
                re.compile(pattern)
            except re.error:
                raise ProcedureDataError(f"Mẫu {entry['id']}: từ khóa định tuyến không hợp lệ: {pattern!r}.") from None
    return {"fields": catalog, "templates": entries}


def load_config(path: Path | None = None) -> dict[str, Any]:
    return _cached(path or TEMPLATES_FILE, parse_config)


@dataclass
class Template:
    id: str
    title: str
    submission: str
    available: bool = True
    problem: str = ""
    data: dict[str, Any] = field(default_factory=dict)


def _fields(entry: dict, catalog: dict) -> list[dict[str, Any]]:
    required, optional = set(entry.get("required") or []), set(entry.get("optional") or [])
    labels = entry.get("labels") or {}
    result = []
    for name in entry["fields"]:
        spec = catalog[name] or {}
        result.append({
            "name": name, "label": labels.get(name, spec.get("label", name)),
            "required": name in required or (bool(spec.get("required")) and name not in optional),
            "multiline": bool(spec.get("multiline")),
        })
    return result


def _build(entry: dict, catalog: dict, table: ProcedureTable) -> dict[str, Any]:
    lookup = entry.get("procedure") or {}
    row = table.find(tag=lookup.get("tag"), name=lookup.get("name"))
    submission = entry["submission"]
    tag = entry.get("tag") or lookup.get("tag") or ""
    if tag and tag not in row.tags:
        raise ProcedureDataError(f"Mục «{row.name}» không còn nhãn [{tag}].")
    if submission == "in_person" and not row.submit_at:
        raise ProcedureDataError(f"Bảng thủ tục không còn ghi «{row.name}» nộp trực tiếp.")
    if submission == "guide" and not (row.other_links and row.note):
        raise ProcedureDataError(f"Bảng thủ tục không còn link hoặc nơi liên hệ cho «{row.name}».")
    recipient = ""
    if submission == "email" and row.emails:
        pinned = str(entry.get("recipient") or "").lower()
        if pinned and pinned not in row.emails:
            raise ProcedureDataError(f"Địa chỉ {pinned} không có trong mục «{row.name}».")
        if not pinned and len(row.emails) > 1:
            raise ProcedureDataError(f"Mục «{row.name}» có nhiều email; cấu hình cần chọn recipient.")
        recipient = pinned or row.emails[0]
    if submission == "guide":
        recipient_name = ""  # the row's own note names the office and room
    elif entry.get("recipient_name"):
        recipient_name = entry["recipient_name"]
    else:
        recipient_name = OFFICE + (f" — chuyên viên {row.staff}" if row.staff else "")
    see_also = []
    for ref in entry.get("see_also") or []:
        other = table.find(tag=ref.get("tag"), name=ref.get("name"))
        links = other.form_links + other.other_links
        see_also.append({"title": other.name, "url": links[0].url if links else "", "note": other.note})
    return {
        "id": entry["id"], "title": entry["title"], "description": entry.get("description", ""),
        "kind": submission, "procedure": row.name, "subject_tag": tag,
        "recipient_name": recipient_name, "recipient_email": recipient,
        "recipient_missing": submission == "email" and not recipient,
        "submit_at": row.submit_at, "procedure_note": row.note,
        "form_url": row.form_links[0].url if row.form_links else "",
        "links": [{"label": link.label, "url": link.url} for link in row.other_links],
        "see_also": see_also,
        "fields": _fields(entry, catalog) if entry.get("fields") else [],
        "notice": " ".join(entry.get("notice", "").split()),
        "heading": entry.get("heading", ""), "purpose": entry.get("purpose", ""),
        "attachments": list(entry.get("attachments") or []),
        "source": {"title": table.title, "url": table.url},
    }


def templates(table_path: Path | None = None, config_path: Path | None = None) -> list[Template]:
    """Every configured template, each either built from the table or marked unavailable with the reason."""
    config = load_config(config_path)
    try:
        table, table_problem = load_table(table_path), ""
    except ProcedureDataError as error:
        table, table_problem = None, str(error)
    result = []
    for entry in config["templates"]:
        item = Template(entry["id"], entry["title"], entry["submission"])
        try:
            if table is None:
                raise ProcedureDataError(table_problem)
            item.data = _build(entry, config["fields"], table)
        except ProcedureDataError as error:
            item.available, item.problem = False, str(error)
        result.append(item)
    return result


def routing_rules(config_path: Path | None = None) -> list[tuple[str, list[str]]]:
    """(template id, folded-text patterns) in priority order; routing does not need the table.

    Runs for every chat message that asks for a form: a broken configuration gives no template-specific rules (the
    card then lists the templates and explains the problem) instead of failing the whole chat turn."""
    try:
        config = load_config(config_path)
    except ProcedureDataError as error:
        logger.warning("student_requests_config_unusable: %s", error)
        return []
    return [(entry["id"], list(entry.get("keywords") or [])) for entry in config["templates"]]
