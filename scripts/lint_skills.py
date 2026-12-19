"""Check that every built-in skill's SKILL.md and the tools of the MCP server ``mcp_servers`` agree (bước 5 của
docs/mcp_server_plan.md):

    .\\.venv\\Scripts\\python.exe -X utf8 scripts/lint_skills.py

Exit 0 when clean, 1 with one line per problem. Checked, for each ``skills/<folder>/SKILL.md``:

- the section «MCP server `mcp_servers`» exists and names the preflight ``mcp__system__ping``;
- its steps table (``| Bước | Tool | Tham số | Khi nào |``) has rows, each with a full tool name
  ``mcp__<server>__<tool>`` of a tool in ``mcp_servers/tools/<server>/`` (the sub-server it sits in, owner
  2026-12-18); the arguments named in «Tham số» are properties of the tool's ``inputSchema`` and include every
  required one;
- its error table (``| error_code | ... |``) covers the six error codes of the server;
- its migration table (``| Script cũ | Tool mới |``) exists, and every tool it names exists;
- every ``mcp__<server>__<tool>`` anywhere in the file whose ``<server>`` is a sub-server (or the old name
  ``mcp_servers``) is a tool of that sub-server;
- both ways between skills and tools: a tool whose ``tool.yaml`` lists the skill in ``skills`` is in its steps
  table, and a tool of its steps table lists the skill (or is shared: ``skills: []``);
- the skill folder has no ``scripts/`` (the code is in app/skill_runtime/ since 4g), the text has no command running
  an old script (``python … scripts/``, ``skills/<folder>/scripts``) outside the migration table, and every repo path
  it names in backticks exists;
- what the agent loop's ``skill_view`` serves for the skill (its ``description`` and the body of SKILL.md,
  skills/registry.py ``skill_document``) is shorter than ``SKILL_VIEW_LIMIT`` (8000 characters,
  app/core/agent/tools.py): a longer one is cut (RISKS.md B4). Move details to ``references/`` and point to them.

Also: every skill id in a ``tool.yaml`` is a skill, and ``mcp_servers/SKILL_TOOL_MAP.json`` / ``.md`` are current
(``python -X utf8 -m mcp_servers.scripts.build_skill_map``).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_servers.scripts import build_skill_map as skill_map  # noqa: E402

CODES = ("INVALID_INPUT", "NOT_FOUND", "TIMEOUT", "UPSTREAM_ERROR", "PERMISSION_DENIED", "INTERNAL")
OLD_COMMAND = re.compile(r"python[^\n`]*\bscripts/|\bskills/[a-z_]+/scripts\b|\bskills\.[a-z_]+\.scripts\b")
SKILL_VIEW_LIMIT = 8000  # app/core/agent/tools.py; tests/skill_system/test_lint_skills_limit.py keeps them equal
REPO_PATH = re.compile(r"`((?:app|skills|mcp_servers|scripts|config|docs|tests|web|desktop)/[^`\s<>*{}]*)`")


def _outside_migration(text: str) -> str:
    """The text without the migration table (its rows name the old scripts on purpose)."""
    kept, skipping = [], False
    for line in text.splitlines():
        is_row = line.lstrip().startswith("|")
        if is_row and line.replace(" ", "").lower().startswith("|scriptcũ|"):
            skipping = True
        elif not is_row:
            skipping = False
        if not skipping:
            kept.append(line)
    return "\n".join(kept)


def skill_view_text(skill_md: Path) -> str:
    """What ``skill_view`` serves for a SKILL.md, built as skills/registry.py ``skill_document`` builds it (without
    importing the app): the front matter's ``description``, then the body."""
    text = skill_md.read_text(encoding="utf-8").replace("\r\n", "\n")
    end = text.index("\n---\n", 3)
    front = yaml.safe_load(text[3:end]) or {}
    body = text[end + len("\n---\n"):].strip()
    return f"Mô tả (khi nào dùng):\n{str(front.get('description', '')).strip()}\n\n{body}"


def lint_skill(doc: skill_map.SkillDoc, tools: dict[str, dict], skills_dir: Path) -> list[str]:
    where = f"skills/{doc.folder}/SKILL.md"
    problems = []
    if (skills_dir / doc.folder / "scripts").exists():
        problems.append(f"skills/{doc.folder}/scripts/ còn tồn tại: code của skill nằm ở app/skill_runtime/{doc.folder}/")
    if doc.section is None:
        return problems + [f"{where}: thiếu mục «{skill_map.SECTION}»"]
    if f"`{skill_map.PING}`" not in doc.section:
        problems.append(f"{where}: mục server không có bước kiểm tra trước `{skill_map.PING}`")
    if not doc.steps:
        problems.append(f"{where}: thiếu bảng các bước (| Bước | Tool | Tham số | Khi nào |)")
    for step in doc.steps:
        manifest = tools.get(step.tool)
        if manifest is None:
            problems.append(f"{where}: bảng các bước gọi «{step.tool}», không phải tool đầy đủ của server")
            continue
        if step.server != manifest.get("server"):
            problems.append(f"{where}: bảng các bước ghi mcp__{step.server}__{step.tool}, tool ở server con "
                            f"«{manifest.get('server')}»: {skill_map.full_name(step.tool, manifest)}")
        schema = manifest.get("inputSchema") or {}
        known, required = set(schema.get("properties", {})), set(schema.get("required", []))
        if unknown := [name for name in step.params if name not in known]:
            problems.append(f"{where}: {step.tool} không có tham số {', '.join(unknown)} (inputSchema: "
                            f"{', '.join(sorted(known)) or 'không có'})")
        if missing := sorted(required - set(step.params)):
            problems.append(f"{where}: {step.tool} thiếu tham số bắt buộc {', '.join(missing)} trong «Tham số»")
        owners = manifest.get("skills") or []
        if owners and doc.id not in owners:
            problems.append(f"{where}: gọi {step.tool} nhưng tool.yaml của nó không liệt kê skill {doc.id}")
    if missing_codes := [code for code in CODES if code not in doc.errors]:
        problems.append(f"{where}: bảng error_code thiếu {', '.join(missing_codes)}")
    if not doc.migration:
        problems.append(f"{where}: thiếu bảng chuyển đổi (| Script cũ | Tool mới |)")
    servers = {manifest.get("server") for manifest in tools.values()} | {"mcp_servers"}
    named = {(server, name) for server, name in skill_map.TOOL_NAME.findall(doc.text) if server in servers}
    if unknown_tools := sorted(f"mcp__{server}__{name}" for server, name in named
                               if (tools.get(name) or {}).get("server") != server):
        problems.append(f"{where}: nhắc tool không có trên server: {', '.join(unknown_tools)}")
    in_steps = {step.tool for step in doc.steps}
    for name, manifest in tools.items():
        if doc.id in (manifest.get("skills") or []) and name not in in_steps:
            problems.append(f"{where}: tool {name} ghi skill {doc.id} trong tool.yaml nhưng không có trong bảng các bước")
    shown = len(skill_view_text(skills_dir / doc.folder / "SKILL.md"))
    if shown >= SKILL_VIEW_LIMIT:
        problems.append(f"{where}: skill_view trả {shown} ký tự, phải dưới {SKILL_VIEW_LIMIT} (bị cắt phần cuối): "
                        "chuyển phần chi tiết sang references/ và trỏ tới")
    text = _outside_migration(doc.text)
    for match in OLD_COMMAND.finditer(text):
        problems.append(f"{where}: còn lệnh hay đường dẫn script cũ «{match.group(0)}» ngoài bảng chuyển đổi")
    for path in REPO_PATH.findall(text):
        if not (skill_map.ROOT / path.split("::")[0].rstrip("/")).exists():
            problems.append(f"{where}: đường dẫn `{path}` không tồn tại")
    return problems


def lint(tools_dir: Path = skill_map.TOOLS, skills_dir: Path = skill_map.SKILLS, check_map: bool = True) -> list[str]:
    tools = skill_map.manifests(tools_dir)
    docs = skill_map.skill_docs(skills_dir)
    problems = [problem for doc in docs for problem in lint_skill(doc, tools, skills_dir)]
    ids = {doc.id for doc in docs}
    for name, manifest in tools.items():
        for skill in manifest.get("skills") or []:
            if skill not in ids:
                problems.append(f"mcp_servers/tools/{manifest.get('server')}/{name}/tool.yaml: skill «{skill}» không có")
    if check_map:
        problems += [f"{path.relative_to(skill_map.ROOT).as_posix()} cũ: chạy "
                     "`python -X utf8 -m mcp_servers.scripts.build_skill_map`"
                     for path in skill_map.stale(skill_map.outputs(tools_dir, skills_dir))]
    return problems


def main() -> int:
    problems = lint()
    for problem in problems:
        print(problem)
    tools, docs = skill_map.manifests(), skill_map.skill_docs()
    print(f"lint_skills: {len(docs)} skill, {len(tools)} tool, {len(problems)} lỗi", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
