"""Stable, source-isolated corpus build used by rebuild_input.py."""

from collections import Counter, defaultdict
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import shutil

import yaml

from scripts.rebuild_input import (ROOT, ARCHIVE, RELEASE, archive_note, clean_body, digest, exclusion,
                                   fold, frontmatter, prepare_archive, route, sections,
                                   token_chunk_count, unused_reviews)

VALID_TYPES = {"quy_che", "quy_dinh", "huong_dan", "thong_bao", "quyet_dinh"}
VALIDITY = {"hien_hanh", "khoa_cu", "chua_xac_nhan_hieu_luc"}
VERIFY = {"toan_van_pdf", "trang_web", "bang_tu_anh", "ocr_da_soat", "nguon_ngoai"}
# "nguon_ngoai": owner-approved (2026-11-25) reference material from outside *.hust.edu.vn (news, official fanpages,
# government legal texts). Source id "tk-<slug>-<year>", a `publisher` field, labelled THAM_KHAO, never DA_DOI_CHIEU.
EXTERNAL = "nguon_ngoai"
LEVELS = {"dai_hoc", "thac_si", "tien_si", "kscs"}
REQUIRED = {"source_id", "topic", "title", "doc_type", "decision_number", "issued_on",
            "effective_from", "supersedes", "validity", "applies_to", "source_url",
            "linked_from", "retrieved_on", "verification"}


def validate(metadata: dict, path: Path, topics: dict) -> None:
    missing = REQUIRED - metadata.keys()
    if missing:
        raise ValueError(f"{path}: missing frontmatter: {', '.join(sorted(missing))}")
    sid = metadata["source_id"]
    if not isinstance(sid, str) or re.fullmatch(r"S\d+", sid, re.I):
        raise ValueError(f"{path}: invalid/reserved source_id: {sid!r}")
    if not re.fullmatch(r"(?:qd\d+-\d{4}|(?:hd|tb|tk)-[a-z0-9-]+-(?:\d{4}|\d{5}))", sid):
        raise ValueError(f"{path}: source_id must be stable ASCII type-number-year or hd/tb/tk-slug-year: {sid!r}")
    if sid.startswith("tk-") != (metadata.get("verification") == EXTERNAL):
        raise ValueError(f"{path}: tk- source ids are exactly the outside references (verification: {EXTERNAL})")
    if metadata.get("verification") == EXTERNAL and not metadata.get("publisher"):
        raise ValueError(f"{path}: an outside reference needs `publisher`")
    if metadata["topic"] not in topics or metadata["doc_type"] not in VALID_TYPES:
        raise ValueError(f"{path}: invalid topic or doc_type")
    if metadata["validity"] not in VALIDITY or metadata["verification"] not in VERIFY:
        raise ValueError(f"{path}: invalid validity or verification")
    if not isinstance(metadata["supersedes"], list):
        raise ValueError(f"{path}: supersedes must be a list")
    applies = metadata["applies_to"]
    if not isinstance(applies, dict) or not isinstance(applies.get("level"), list) or not applies["level"]:
        raise ValueError(f"{path}: applies_to.level must be a nonempty list")
    if set(applies["level"]) - LEVELS or "cohorts" not in applies or "programs" not in applies:
        raise ValueError(f"{path}: invalid/incomplete applies_to")
    for field in ("title", "source_url", "retrieved_on"):
        if not metadata[field]:
            raise ValueError(f"{path}: empty {field}")
    if not str(metadata["source_url"]).startswith("https://"):
        raise ValueError(f"{path}: source_url must use HTTPS")
    if not is_hust_url(metadata["source_url"]) and not metadata["linked_from"] and metadata["verification"] != EXTERNAL:
        raise ValueError(f"{path}: external source requires linked_from HUST page")
    if "expires_on" in metadata:
        expiry(metadata, path)
    if metadata["linked_from"] and not is_hust_url(metadata["linked_from"]):
        raise ValueError(f"{path}: linked_from must be an https://*.hust.edu.vn page: {metadata['linked_from']!r}")


def expiry(metadata: dict, where="") -> date | None:
    """Optional `expires_on` (ISO date): the last date a time-bound notice states (deadline or event).
    After it the notice is labelled expired in its context, so "hạn đóng học phí kỳ này" is not answered
    from a past round as if the deadline were still open."""
    value = metadata.get("expires_on")
    if value is None:
        return None
    try:
        return value if isinstance(value, date) else date.fromisoformat(str(value))
    except ValueError:
        raise ValueError(f"{where}: expires_on must be an ISO date (YYYY-MM-DD): {value!r}") from None


def is_hust_url(value) -> bool:
    match = re.match(r"https://([^/?#:]+)(?::443)?(?:[/?#]|$)", str(value or ""))
    host = match.group(1).lower() if match else ""
    return host == "hust.edu.vn" or host.endswith(".hust.edu.vn")


def normalize_pdf_lines(value: str) -> str:
    """Join visual PDF wraps without changing any non-whitespace character."""
    lines = value.splitlines()
    out = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            if out and out[-1] != "":
                out.append("")
            continue
        special = (re.match(r"(?:\d+[.)]|[a-zđ][.)]|[-+])\s", stripped, re.I)
                   or stripped.startswith("|") or stripped.startswith("<!--")
                   or stripped.startswith("**") or re.match(r"[IVX]+\.\s", stripped))
        previous = out[-1] if out else ""
        if previous and not special and not previous.startswith("|") and not previous.startswith("<!--"):
            out[-1] += " " + stripped
        else:
            out.append(stripped)
    paragraphs = "\n".join(out).strip().split("\n\n")
    merged = []
    for paragraph in paragraphs:
        if (merged and paragraph and re.match(r"^[a-zà-ỹ]", paragraph)
                and not re.match(r"^[a-zđ][.)]\s", paragraph, re.I)
                and not re.search(r"[.!?:;|]\s*$", merged[-1])):
            merged[-1] += " " + paragraph
        else:
            merged.append(paragraph)
    result = "\n\n".join(merged)
    assert re.sub(r"\s+", "", result) == re.sub(r"\s+", "", value)
    return result


def split_content(body: str, available: int, encode) -> list[str]:
    """Cut on paragraphs, list items, then sentence boundaries; never inside a word."""
    if len(encode(body)) <= available:
        return [body]
    blocks = []
    for paragraph in re.split(r"\n\s*\n", body):
        if not paragraph.strip():
            continue
        lines = paragraph.splitlines()
        if len(lines) > 2 and lines[0].startswith("|") and re.fullmatch(r"[\s|:\-]+", lines[1]):
            header = lines[:2]
            for row in lines[2:]:
                blocks.append("\n".join(header + [row]))
        elif len(encode(paragraph)) <= available:
            blocks.append(paragraph)
        else:
            blocks.extend(lines)
    atoms = []
    for block in blocks:
        if len(encode(block)) <= available:
            atoms.append(block)
            continue
        sentences = re.split(r"(?<=[.!?;])\s+(?=[A-ZÀ-Ỹ0-9])", block)
        for sentence in sentences:
            if len(encode(sentence)) > available:
                raise ValueError("Single sentence/table row exceeds chunk budget; review source split manually: " + sentence[:90])
            atoms.append(sentence)
    result, current, current_header = [], "", None
    for atom in atoms:
        lines = atom.split("\n")
        header = "\n".join(lines[:2]) if len(lines) == 3 and lines[0].startswith("|") else None
        if header is not None and header == current_header:
            # The next row of the table this piece already holds: one header per piece, not one per row
            # (the khoản 6 grade table was nine one-row tables, 2026-11-23).
            candidate = current + "\n" + lines[2]
        else:
            candidate = atom if not current else current + "\n\n" + atom
        if current and len(encode(candidate)) > available:
            result.append(current); current = atom
        else:
            current = candidate
        current_header = header
    if current:
        result.append(current)
    return result


OVERRIDE_KEYS = ("level", "cohorts", "programs")


def parse_scope_override(value: str, where: str = "") -> dict:
    """Parse "level=a,b; cohorts=…; programs=…". A value may contain ";" (only a known key starts a new
    part); an unknown or repeated key, or text before the first key, is an error naming the section."""
    starts = list(re.finditer(r"(?:^|;)\s*([A-Za-z_]+)\s*=", value))
    if not starts or value[:starts[0].start()].strip():
        raise ValueError(f"{where}: applies_to override must be key=value parts: {value!r}")
    scope = {}
    for index, match in enumerate(starts):
        key = match.group(1)
        if key not in OVERRIDE_KEYS:
            raise ValueError(f"{where}: unknown applies_to key {key!r} (allowed: {', '.join(OVERRIDE_KEYS)})")
        if key in scope:
            raise ValueError(f"{where}: repeated applies_to key {key!r}")
        end = starts[index + 1].start() if index + 1 < len(starts) else len(value)
        scope[key] = value[match.end():end].strip()
        if not scope[key]:
            raise ValueError(f"{where}: empty applies_to value for {key!r}")
    return scope


def superseded_by(metadata_by_source: dict) -> dict:
    """source_id -> ["<newer source_id> thay thế <its supersedes entry>"], when a newer source's `supersedes` entry
    names this source's decision number (e.g. hd-ngoaingu-k71-2026 replaces QĐ 10728 from K71), so every
    chunk of the older text says it was replaced instead of reading as the rule for every cohort."""
    result = defaultdict(list)
    for newer, metadata in sorted(metadata_by_source.items()):
        for entry in metadata.get("supersedes") or []:
            for older, other in metadata_by_source.items():
                number = other.get("decision_number")
                if older != newer and number and re.search(rf"(?<![\w/]){re.escape(number)}(?![\w/])", str(entry)):
                    result[older].append(f"{newer} thay thế {entry}")
    return dict(result)


def section_context(heading: str, sid: str, metadata: dict, body: str, where: str = "",
                    today: date | None = None, replaced_by: list[str] = ()) -> tuple[str, str]:
    where = where or f"{sid}: {heading}"
    override = re.search(r"<!--\s*applies_to:\s*([^>]+?)\s*-->", body)
    section_scope = {}
    level = metadata["applies_to"]["level"]
    if override:
        section_scope = parse_scope_override(override.group(1), where)
        if "level" in section_scope:
            level = [item.strip() for item in section_scope["level"].split(",")]
            if set(level) - LEVELS:
                raise ValueError(f"{where}: invalid level override: {override.group(0)}")
        body = body.replace(override.group(0), "").strip()
    issued = f" ngày {metadata['issued_on']}" if metadata.get("issued_on") else ""
    effective = f"; hiệu lực từ {metadata['effective_from']}" if metadata.get("effective_from") else ""
    decision = f", QĐ {metadata['decision_number']}" if metadata.get("decision_number") else ""
    scope = metadata["applies_to"]
    cohorts = scope.get("cohorts") or "không nêu riêng"
    programs = scope.get("programs") or "không nêu riêng"
    cohorts = section_scope.get("cohorts", cohorts)
    programs = section_scope.get("programs", programs)
    if "Điều 47 — QĐ 5445/" in heading:
        cohorts = "các khóa NCS theo mốc công nhận tại Điều 47"
    elif "Điều 48 — QĐ 5445/" in heading:
        cohorts = "tất cả các khóa; ngoại lệ theo khoản 1–2 Điều 48"
    elif "Điều 7 — QĐ 10728/" in heading:
        cohorts = "K70 (từ K71 thay bằng hd-ngoaingu-k71-2026); ngoại lệ các khóa trước theo khoản 2 Điều 7"
    if "Điều 1 — QĐ 5445/" in heading:
        programs = "chính quy, vừa làm vừa học và cấp văn bằng theo Điều 1"
    elif re.search(r"Điều (?:2[1-6]) — QĐ 5445/", heading):
        programs = "kỹ sư chuyên sâu"
    elif re.search(r"Điều (?:2[7-9]|3[0-6]) — QĐ 5445/", heading):
        programs = "thạc sĩ"
    elif re.search(r"Điều (?:3[7-9]|4[0-6]) — QĐ 5445/", heading):
        programs = "tiến sĩ"
    elif "QĐ 10728/" in heading:
        programs = "đại học chính quy; yêu cầu cụ thể theo phụ lục"
    elif "QĐ 7737/" in heading:
        programs = "kỹ sư chuyên sâu"
    level_names = {"dai_hoc": "đại học", "kscs": "kỹ sư chuyên sâu", "thac_si": "thạc sĩ", "tien_si": "tiến sĩ"}
    validity_names = {"hien_hanh": "hiện hành", "khoa_cu": "khóa cũ", "chua_xac_nhan_hieu_luc": "chưa xác nhận hiệu lực"}
    verify_names = {"toan_van_pdf": "toàn văn PDF", "trang_web": "trang web",
                    "bang_tu_anh": "bảng từ ảnh", "ocr_da_soat": "OCR đã soát"}
    level_label = ", ".join(level_names[item] for item in level)
    if metadata["verification"] == EXTERNAL:
        note = (f"> Văn bản: {metadata['title']}; tham khảo, không phải văn bản trên website chính thức của Trường.\n"
                f"> Áp dụng: {level_label}; khóa: {cohorts}; chương trình: {programs}.\n"
                f"> Nguồn: {sid}; THAM_KHAO_NGOAI ({metadata['publisher']}; truy cập {metadata['retrieved_on']}).\n\n")
        return note, body
    validity = validity_names[metadata["validity"]]
    expires = expiry(metadata, where)
    if expires:
        shown = f"{expires.day:02d}/{expires.month:02d}/{expires.year}"
        validity = (f"ĐÃ HẾT HẠN (mốc cuối của thông báo: {shown}); chỉ dùng tham khảo"
                    if (today or date.today()) > expires else f"{validity}; mốc cuối của thông báo: {shown}")
    if replaced_by:
        validity += "; " + " | ".join(replaced_by)
    note = (f"> Văn bản: {metadata['title']}{decision}{issued}{effective}; {validity}.\n"
            f"> Áp dụng: {level_label}; khóa: {cohorts}; chương trình: {programs}.\n"
            f"> Nguồn: {sid}; DA_DOI_CHIEU ({verify_names[metadata['verification']]}, đối chiếu {metadata['retrieved_on']}).\n\n")
    return note, body


# A split section repeats its editorial notes in every part; each part keeps at least this many content tokens.
NOTE_MIN_CONTENT = 100


def render_group(topic_title: str, units: list[dict], budget: int, encode) -> list[str]:
    header = f"# HUST — {topic_title}\n\n"
    docs, current = [], header
    for unit in units:
        context = unit["context"]
        available = budget - len(encode(header + f"## {unit['heading']}\n\n" + context)) - 16
        minimum = 250 if "Nguồn: hd-ngoaingu-k71-2026" in context else 400
        if available < minimum:
            raise ValueError(f"Context leaves under 400 content tokens: {context[:100]}")
        pieces = split_content(unit["body"], available, encode)
        if len(pieces) > 1:
            # An editorial note (a warning such as "khác Quy chế đào tạo 2025") must travel with every part
            # of a split section, like the context lines; otherwise a part is read without its warning.
            paragraphs = re.split(r"\n\s*\n", unit["body"].strip())
            notes = [p for p in paragraphs if p.startswith("Ghi chú biên tập:")]
            note_tokens = len(encode("\n\n" + "\n\n".join(notes))) if notes else 0
            if notes and available - note_tokens < NOTE_MIN_CONTENT:
                raise ValueError(f"Editorial note too long to repeat in every part of a split section "
                                 f"(shorten it): {unit['heading']}")
            if notes:
                rest = "\n\n".join(p for p in paragraphs if not p.startswith("Ghi chú biên tập:"))
                if not rest.strip():
                    raise ValueError(f"Section holds only editorial notes larger than one part: {unit['heading']}")
                pieces = [piece + "\n\n" + "\n\n".join(notes)
                          for piece in split_content(rest, available - note_tokens, encode) if piece.strip()]
        for index, piece in enumerate(pieces):
            heading = unit["heading"]
            if index:
                numbers = re.findall(r"(?m)^(\d+)\.", piece)
                span = numbers[0] if numbers and numbers[0] == numbers[-1] else (f"{numbers[0]}–{numbers[-1]}" if numbers else "")
                suffix = f" (tiếp — khoản {span})" if numbers else " (tiếp)"
                heading += suffix
            section = f"## {heading}\n\n{context}{piece}\n\n"
            if len(encode(current + section)) > budget:
                if current != header:
                    docs.append(current.rstrip() + "\n")
                current = header
            if len(encode(current + section)) > budget:
                raise ValueError(f"Section cannot fit budget: {heading}")
            current += section
    if current != header:
        docs.append(current.rstrip() + "\n")
    return docs


def dedupe_key(topic: str, scope, heading: str, body: str) -> tuple:
    """The heading is part of the key: identical bodies under different headings (e.g. one assessment
    table shared by MI1111 and MI1113) must each stay findable by their own course code."""
    return topic, str(scope), heading.casefold(), re.sub(r"\s+", " ", body).casefold()


def write_outputs(outputs: dict, folder: Path) -> None:
    """Write {relative path: text} under folder: the staging draft always, the repository root only on
    --publish (data/source_registry.json is read by the running app, so a dry run must not touch it)."""
    for relative, content in outputs.items():
        (folder / relative).parent.mkdir(parents=True, exist_ok=True)
        (folder / relative).write_text(content, encoding="utf-8")


MOVED_LINKS = ROOT / "config/moved_links.json"


def load_moved_links(path: Path = MOVED_LINKS) -> dict[str, str]:
    """Checked {old link: new link} for pages that moved (ctt.hust.edu.vn closed 2026-12, old http:// and www.
    addresses of school sites, a host typo); {} without the file."""
    if not path.is_file():
        return {}
    return {old: item["new"] for old, item in json.loads(path.read_text(encoding="utf-8"))["links"].items()}


def moved_links(text: str, links: dict[str, str]) -> str:
    """``text`` with each old link replaced, only where the whole link ends (``baiviet=43`` is not ``baiviet=4340``).
    The importers copy official pages word for word; the link is the one thing changed when the page moved."""
    for old in sorted(links, key=len, reverse=True):
        text = re.sub(re.escape(old) + r"(?![\w%=&])", lambda _: links[old], text)
    return text


def build(budget: int = 640, publish: bool = False, today: date | None = None) -> dict:
    today = today or date.today()  # expired notices (expires_on) are labelled against the build date
    import tiktoken
    os.environ.setdefault("TIKTOKEN_CACHE_DIR", str(ROOT / ".cache/tiktoken"))
    encode = tiktoken.get_encoding("o200k_base").encode
    hashes = prepare_archive()
    topics = json.loads((ROOT / "config/corpus_topics.json").read_text(encoding="utf-8"))
    archive_ids = json.loads((ROOT / "config/source_ids.json").read_text(encoding="utf-8"))
    links = load_moved_links()
    if set(archive_ids) != set(hashes) or len({v["source_id"] for v in archive_ids.values()}) != 60:
        raise ValueError("Frozen archive source IDs do not match archive sha256.json")
    file_topics = {stem: key for key, topic in topics.items() for stem in topic["files"]}
    registry, manifest, indexed = {}, [], defaultdict(list)
    excluded = defaultdict(list)
    seen = {}
    archive_sections = []
    update_files = sorted((ROOT / "data/corpus_updates").rglob("*.md"))
    replacements = superseded_by({meta.get("source_id"): meta for meta in
                                  (frontmatter(p.read_text(encoding="utf-8"))[0] for p in update_files)})
    source_topics = set()
    inputs = [(p, False) for p in sorted(ARCHIVE.glob("*.md"))] + [(p, True) for p in update_files]
    for path, updated in inputs:
        raw = path.read_text(encoding="utf-8")
        metadata, text = frontmatter(raw)
        if updated:
            validate(metadata, path, topics)
            text = moved_links(text, links)
            sid, topic = metadata["source_id"], metadata["topic"]
            if path.parent.name != sid or path.name != f"{sid}__{topic}.md":
                raise ValueError(f"{path}: path does not match source_id/topic")
            if (sid, topic) in source_topics:
                raise ValueError(f"Duplicate source_id/topic: {sid}/{topic}")
            source_topics.add((sid, topic))
        else:
            sid = archive_ids[path.name]["source_id"]
            topic = file_topics.get(path.stem)
            if not topic and path.stem != "tai_lieu_bo_sung":
                raise ValueError(f"Unmapped archive: {path.name}")
        if sid in registry and not updated:
            raise ValueError(f"Duplicate source_id: {sid}")
        if sid in registry and updated and registry[sid]["metadata"]["source_url"] != metadata["source_url"]:
            raise ValueError(f"Duplicate source_id with conflicting URL: {sid}")
        value = registry.setdefault(sid, {"file": str(path.relative_to(ROOT)), "files": [],
                                         "metadata": metadata, "urls": [],
                                         "verification": "DA_DOI_CHIEU" if updated and metadata["verification"] != EXTERNAL
                                         else "THAM_KHAO"})
        value["files"].append(str(path.relative_to(ROOT)))
        value["urls"] = sorted(set(value["urls"] + re.findall(r"https?://[^\s<>\])]+", raw)))
        value["sha256"] = digest(path) if len(value["files"]) == 1 else None
        scope_match = re.search(r"^>\s*Phạm vi:\s*(.+)$", text, re.M)
        document_scope = scope_match[1].split(". ")[0].strip().rstrip(".") if scope_match else None
        for section in sections(text):
            if not updated:
                archive_sections.append((path.stem, section.heading))
            choice = None if updated else exclusion(path.stem, section.heading, section.body)
            row = {"source_id": sid, "heading": section.heading,
                   "body_sha256": hashlib.sha256(section.body.encode()).hexdigest()}
            if not choice and all(not line.strip() or line.lstrip().startswith(">") for line in section.body.splitlines()):
                row.update(status="scope", reason="Scope moved into context/registry")
                manifest.append(row); continue
            if choice:
                row.update(status=choice[0], reason=choice[1])
                excluded[choice[0]].append(f"## {sid} — {section.heading}\n\n{section.body}\n")
                manifest.append(row); continue
            body = clean_body(section.body, keep_links=updated)
            if not body:
                row.update(status="sources", reason="Only source links")
                manifest.append(row); continue
            selected_topic = topic if updated else route(topic, section.local_heading)
            scope = metadata.get("scope") or metadata.get("year") or "phạm vi theo mục gốc"
            key = dedupe_key(selected_topic, scope, section.heading, body)
            if key in seen:
                row.update(status="duplicate", canonical=seen[key]); manifest.append(row); continue
            seen[key] = f"{sid}: {section.heading}"
            if updated:
                context, body = section_context(section.local_heading, sid, metadata, body,
                                                f"{path.relative_to(ROOT)}: {section.heading}", today,
                                                replacements.get(sid, ()))
                body = normalize_pdf_lines(body) if metadata["verification"] == "toan_van_pdf" else body
            else:
                body += archive_note(path.stem, section.heading)
                hints = list(dict.fromkeys(re.findall(r"K\d{2}|20\d{2}(?:[–-]20\d{2})?", section.root_title)))
                scope_label = document_scope or (("; ".join(hints) + "; " if hints else "") + "phạm vi theo nội dung; không mặc định cho mọi khóa")
                context = f"> Nguồn: {sid}; THAM_KHAO. Phạm vi: {scope_label}.\n\n"
            group_sid = sid if updated else "thamkhao"
            indexed[(selected_topic, group_sid)].append({"heading": section.local_heading,
                                                          "context": context, "body": body, "source_id": sid})
            row.update(status="indexed", topic=selected_topic)
            manifest.append(row)
    unused = unused_reviews(archive_sections)
    if unused:
        raise ValueError("Reviewed archive entries match no section (typo or moved heading?): " + "; ".join(unused))
    stage = ROOT / "data/input_prepared"
    stage.mkdir(parents=True, exist_ok=True)
    generated = {}
    for (topic, group_sid), units in sorted(indexed.items()):
        if group_sid != "thamkhao":
            units.sort(key=lambda u: int(re.search(r"Điều (\d+)", u["heading"]).group(1)) if re.search(r"Điều (\d+)", u["heading"]) else 999)
        docs = render_group(topics[topic]["title"], units, budget, encode)
        for number, content in enumerate(docs, 1):
            name = f"kb_{topic}__{group_sid}_{number:02d}.md"
            (stage / name).write_text(content, encoding="utf-8")
            generated[name] = {"tokens": len(encode(content)), "sha256": digest(stage / name),
                               "topic": topic, "source_ids": sorted(set(re.findall(r"Nguồn: ([A-Za-z0-9-]+)", content)))}
    for stale in stage.glob("kb_*.md"):
        if stale.name not in generated:
            stale.unlink()
    for category, entries in excluded.items():
        dest = ROOT / "data/corpus_review" / f"{category}.md"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(f"# Nội dung ngoài chỉ mục: {category}\n\n" + "\n".join(entries), encoding="utf-8")
    original_tokens = sum(len(encode(p.read_text(encoding="utf-8"))) for p in ARCHIVE.glob("*.md"))
    report = {"release": RELEASE, "archive": str(ARCHIVE.relative_to(ROOT)), "original_files": len(hashes),
              "original_tokens": original_tokens,
              "original_700_overlap_100_chunks": sum(token_chunk_count(len(encode(p.read_text(encoding="utf-8"))), 700, 100) for p in ARCHIVE.glob("*.md")),
              "budget": budget, "active_files": len(generated), "active_tokens": sum(v["tokens"] for v in generated.values()),
              "section_status": dict(Counter(row["status"] for row in manifest)),
              "files": generated, "sections": manifest}
    # A dry run (no --publish) writes only to the staging folder: data/source_registry.json is read by the
    # running app (citation titles/URLs) and the manifest/samples/guide describe what input/ holds (F029).
    outputs = {"reports/input_rebuild_manifest.json": json.dumps(report, ensure_ascii=False, indent=2),
               "data/source_registry.json": json.dumps(registry, ensure_ascii=False, indent=2)}
    lines = ["# Danh mục nguồn", "", "Các URL là nơi truy nguồn; `DA_DOI_CHIEU` và `THAM_KHAO` giữ nguyên ý nghĩa.", ""]
    for sid, item in sorted(registry.items()):
        lines += [f"## {sid}", "", *[f"- Bản ghi: `{p}`" for p in item["files"]], f"- Kiểm chứng: `{item['verification']}`", *[f"- URL: <{url}>" for url in item["urls"]], ""]
    outputs["data/source_registry.md"] = "\n".join(lines)
    samples = []
    for wanted in ("09_ngoai_ngu", "06_datn_tot_nghiep", "11_hoc_phi"):
        candidates = [name for name, info in sorted(generated.items()) if info["topic"] == wanted and any(registry[s]["verification"] == "DA_DOI_CHIEU" for s in info["source_ids"])]
        if not candidates:
            raise ValueError(f"No reviewed sample for {wanted}")
        samples.append(candidates[0])
    outputs["data/input_samples.json"] = json.dumps(samples, ensure_ascii=False, indent=2)
    guide = ["# Bộ dữ liệu tư vấn HUST v4", "", "Archive bất biến: `data/input_archive/original_20261022/`.",
             "Nguồn đã đối chiếu: `data/corpus_updates/<source_id>/`; PDF gốc: `data/corpus_sources/<source_id>/`.",
             "Mỗi file `input/kb_<topic>__<source_id>_<NN>.md` thuộc một nguồn và có tối đa 640 token.",
             "Ghi chú archive nằm trong `kb_<topic>__thamkhao_<NN>.md`.",
             "Dòng `Nguồn:` dùng ID bền vững của văn bản; archive giữ `S001`–`S060`.",
             "`DA_DOI_CHIEU` là bản cập nhật đọc từ nguồn; `THAM_KHAO` là ghi chú gốc chưa đối chiếu toàn văn.",
             "", "## Quy trình", "", "Sửa `data/corpus_updates/`, chạy `python scripts/rebuild_input.py` (bản nháp: `data/input_prepared/`, manifest và danh mục nguồn nháp ở `data/input_prepared/_draft/`), kiểm tra manifest, rồi chạy `--publish`."]
    outputs["docs/input_guide.md"] = "\n".join(guide) + "\n"
    write_outputs(outputs, stage / "_draft")
    if publish:
        target = (ROOT / "input").resolve()
        assert target.parent == ROOT.resolve() and not (ROOT / "input").is_symlink()
        published_path = ROOT / "data/input_published_manifest.json"
        published = json.loads(published_path.read_text(encoding="utf-8")) if published_path.exists() else {}
        for path in target.glob("*.md"):
            if path.name in hashes and digest(path) != hashes[path.name]:
                raise ValueError(f"Archive input changed: {path.name}")
            if path.name.startswith("kb_") and digest(path) not in {published.get(path.name), generated.get(path.name, {}).get("sha256")}:
                raise ValueError(f"Generated input locally changed: {path.name}")
            if path.name not in hashes and not path.name.startswith("kb_"):
                raise ValueError(f"Unrecognized input: {path.name}")
        for name, info in generated.items():
            shutil.copy2(stage / name, target / name)
            assert digest(target / name) == info["sha256"]
        for path in target.glob("*.md"):
            if path.name not in generated:
                path.unlink()
        published_path.write_text(json.dumps({n: i["sha256"] for n, i in generated.items()}, indent=2), encoding="utf-8")
        write_outputs(outputs, ROOT)
    print(json.dumps({key: value for key, value in report.items() if key not in {"files", "sections"}}, ensure_ascii=False, indent=2))
    return report
