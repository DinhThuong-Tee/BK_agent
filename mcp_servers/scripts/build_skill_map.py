"""The map of which skill calls which tool of the server, built from the files (docs/mcp_server_plan.md, bước 5):

    .\\.venv\\Scripts\\python.exe -X utf8 -m mcp_servers.scripts.build_skill_map          # write the map
    .\\.venv\\Scripts\\python.exe -X utf8 -m mcp_servers.scripts.build_skill_map --check  # exit 1 if it is stale

writes ``mcp_servers/SKILL_TOOL_MAP.json`` and ``mcp_servers/SKILL_TOOL_MAP.md`` from two sources that must agree
(``scripts/lint_skills.py`` checks that they do):

- each ``tools/<tool>/tool.yaml``: ``skills`` names the skills that use the tool; an empty list is a shared tool
  («Chung»: ``ping``, ``school_week``, ``list_skills``, ``read_memory``) any skill may call;
- each ``skills/<folder>/SKILL.md``: its section «MCP server `mcp_servers`» has the steps table
  (``| Bước | Tool | Tham số | Khi nào |``), whose rows name the tools the skill calls, in order, with their arguments.

The manifests are read as YAML, not loaded through the registry, so the map builds without importing handlers.
Never edit the two outputs by hand.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "mcp_servers" / "tools"
SKILLS = ROOT / "skills"
OUT_JSON = ROOT / "mcp_servers" / "SKILL_TOOL_MAP.json"
OUT_MD = ROOT / "mcp_servers" / "SKILL_TOOL_MAP.md"
SECTION = "## MCP server `mcp_servers`"
PREFIX = "mcp__mcp_servers__"
TOOL_NAME = re.compile(r"`mcp__mcp_servers__([a-z0-9_]+)`")
TICKED = re.compile(r"`([^`]+)`")


@dataclass
class Step:
    tool: str
    params: list[str]
    when: str


@dataclass
class SkillDoc:
    """What one SKILL.md says (its front matter id and name, and the tables of its server section)."""
    folder: str
    id: str
    name: str
    text: str
    section: str | None
    steps: list[Step] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)  # the codes of the error table
    migration: list[tuple[str, str]] = field(default_factory=list)  # (script cũ, tool mới)


def manifests(tools_dir: Path = TOOLS) -> dict[str, dict]:
    found = {}
    for folder in sorted(tools_dir.iterdir()):
        if folder.is_dir() and not folder.name.startswith(("_", ".")) and (folder / "tool.yaml").is_file():
            found[folder.name] = yaml.safe_load((folder / "tool.yaml").read_text(encoding="utf-8")) or {}
    return found


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _tables(section: str) -> list[list[list[str]]]:
    """The Markdown tables of a section: each a list of rows (header first, the --- row left out)."""
    tables, current = [], []
    for line in section.splitlines():
        if line.lstrip().startswith("|"):
            cells = _cells(line)
            if not all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
                current.append(cells)
        elif current:
            tables.append(current)
            current = []
    if current:
        tables.append(current)
    return tables


def read_skill(folder: Path) -> SkillDoc:
    text = (folder / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    front = yaml.safe_load(text[4:text.index("\n---\n", 3)]) or {}
    section = None
    if SECTION in text:
        start = text.index(SECTION)
        end = text.find("\n## ", start + len(SECTION))
        section = text[start:end if end != -1 else len(text)]
    doc = SkillDoc(folder.name, str(front.get("id", "")), str(front.get("name", "")), text, section)
    for table in _tables(section or ""):
        header = [cell.lower() for cell in table[0]]
        if "tool" in header and "tham số" in header:
            tool_at, params_at, when_at = header.index("tool"), header.index("tham số"), len(header) - 1
            for row in table[1:]:
                if len(row) != len(header):
                    continue
                name = TOOL_NAME.search(row[tool_at])
                params = [] if row[params_at] in ("", "—", "-") else TICKED.findall(row[params_at])
                doc.steps.append(Step(name.group(1) if name else row[tool_at], params, row[when_at]))
        elif header[0] == "error_code":
            doc.errors = [row[0].strip("`") for row in table[1:]]
        elif header[0] == "script cũ":
            doc.migration = [(row[0], row[1]) for row in table[1:] if len(row) >= 2]
    return doc


def skill_docs(skills_dir: Path = SKILLS) -> list[SkillDoc]:
    return [read_skill(folder) for folder in sorted(skills_dir.iterdir())
            if folder.is_dir() and (folder / "SKILL.md").is_file()]


def build(tools: dict[str, dict], docs: list[SkillDoc]) -> dict:
    shared = sorted(name for name, manifest in tools.items() if not manifest.get("skills"))
    skills = {}
    for doc in docs:
        called = []
        for step in doc.steps:
            if step.tool not in called:
                called.append(step.tool)
        skills[doc.id] = {
            "folder": doc.folder, "name": doc.name,
            "tools": sorted(name for name, manifest in tools.items() if doc.id in (manifest.get("skills") or [])),
            "steps": [{"tool": PREFIX + step.tool, "params": step.params} for step in doc.steps],
            "shared_used": [name for name in called if name in shared],
        }
    return {
        "server": "mcp_servers",
        "generated_by": "mcp_servers/scripts/build_skill_map.py",
        "shared": shared,
        "skills": skills,
        "tools": {name: {"full_name": PREFIX + name, "title": manifest.get("title", ""),
                         "skills": list(manifest.get("skills") or []), "runs": manifest.get("runs", "local"),
                         "approval": manifest.get("approval", "none"), "switch": manifest.get("switch"),
                         "params": sorted((manifest.get("inputSchema") or {}).get("properties", {})),
                         "required": list((manifest.get("inputSchema") or {}).get("required", []))}
                  for name, manifest in tools.items()},
    }


def render_md(data: dict) -> str:
    lines = ["# Bản đồ skill ↔ tool của server `mcp_servers`", "",
             "Sinh bằng `python -X utf8 -m mcp_servers.scripts.build_skill_map` từ `tools/*/tool.yaml` (trường `skills`) và",
             "bảng các bước trong `skills/*/SKILL.md`; không sửa tay. `scripts/lint_skills.py` kiểm hai nguồn khớp nhau.", "",
             "## Theo skill", "", "| Skill | Tool riêng | Tool chung dùng trong các bước |", "|---|---|---|"]
    for skill_id, entry in data["skills"].items():
        own = ", ".join(f"`{name}`" for name in entry["tools"]) or "—"
        used = ", ".join(f"`{name}`" for name in entry["shared_used"]) or "—"
        lines.append(f"| `{skill_id}` ({entry['name']}) | {own} | {used} |")
    lines += ["", "## Theo tool", "", "| Tool | Skill | Chạy | Duyệt | Công tắc | Tham số (bắt buộc in đậm) |",
              "|---|---|---|---|---|---|"]
    for name, tool in data["tools"].items():
        params = ", ".join(f"**{p}**" if p in tool["required"] else p for p in tool["params"]) or "—"
        skills = ", ".join(tool["skills"]) or "Chung"
        lines.append(f"| `{tool['full_name']}` | {skills} | {tool['runs']} | {tool['approval']} | "
                     f"{tool['switch'] or '—'} | {params} |")
    return "\n".join(lines) + "\n"


def render_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def outputs(tools_dir: Path = TOOLS, skills_dir: Path = SKILLS) -> dict[Path, str]:
    data = build(manifests(tools_dir), skill_docs(skills_dir))
    return {OUT_JSON: render_json(data), OUT_MD: render_md(data)}


def stale(files: dict[Path, str]) -> list[Path]:
    return [path for path, text in files.items()
            if not path.is_file() or path.read_text(encoding="utf-8").replace("\r\n", "\n") != text]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="chỉ kiểm, không ghi; lệch thì thoát mã 1")
    args = parser.parse_args(argv)
    files = outputs()
    if args.check:
        old = stale(files)
        for path in old:
            print(f"{path.relative_to(ROOT).as_posix()} cũ: chạy lại build_skill_map", file=sys.stderr)
        return 1 if old else 0
    for path, text in files.items():
        path.write_text(text, encoding="utf-8", newline="\n")
        print(path.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    sys.exit(main())
