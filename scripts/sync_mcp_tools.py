"""Write the MCP tools of the skills' API tools into mcp_servers/ (docs/mcp_servers.md).

Each ``Skill.api_tools`` entry is served at POST /v1/tools/<skill id>/<tool> (app/core/mcp/skill_api.py); its MCP tool
is mcp_servers/<skill folder>/tools/<tool>.yaml, whose params come from the tool's argument model. This script writes
the files that are missing: server.yaml (the skill's name and summary, ``builtin: true``) and the tool files. A file already there is
kept, so a hand-edited description stays; ``--force`` rewrites the tool files from the code. ``--check`` writes
nothing and exits 1 when a file is missing or its endpoint or params differ from the code (tests/core/test_mcp_skill_tools.py
runs the same check).

    .\\.venv\\Scripts\\python.exe -X utf8 scripts/sync_mcp_tools.py [--check | --force]

No model is called and nothing outside mcp_servers/ is written.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.mcp import catalog  # noqa: E402
from app.core.mcp import core_tools, drafts  # noqa: E402
from app.core.mcp.skill_api import path_of, served  # noqa: E402
from skills import registry  # noqa: E402

SCALARS = {"string", "integer", "number", "boolean"}
FORMATS = {"date": "YYYY-MM-DD", "time": "HH:MM", "date-time": "YYYY-MM-DDTHH:MM"}


def _plain(schema: dict) -> dict:
    """The schema of a field without its ``null`` alternative (``str | None``)."""
    options = [item for item in schema.get("anyOf", ()) if item.get("type") != "null"]
    return {**schema, **options[0]} if len(options) == 1 else schema


def _inline(node, defs: dict):
    """A JSON schema with its ``$ref`` to ``$defs`` written out and the ``title`` keys dropped (an MCP client reads the
    tool's inputSchema on its own, without the model's definitions)."""
    if isinstance(node, list):
        return [_inline(item, defs) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        return _inline(defs[node["$ref"].rsplit("/", 1)[-1]], defs)
    return {key: _inline(value, defs) for key, value in node.items() if not (key == "title" and isinstance(value, str))}


def params_of(arguments) -> list[dict]:
    """The params of an MCP tool, from a ``ToolArguments`` model's JSON schema."""
    schema = arguments.model_json_schema()
    required = set(schema.get("required", ()))
    params = []
    for name, field in schema.get("properties", {}).items():
        field = _plain(field)
        kind = field.get("type", "string")
        if kind not in SCALARS | {"array"}:
            raise SystemExit(f"{arguments.__name__}.{name}: type {kind} has no MCP param form; give it a simple type")
        notes = [field.get("description") or ""]
        if field.get("format") in FORMATS:
            notes.append(f"định dạng {FORMATS[field['format']]}")
        if "default" in field and field["default"] not in (None, "", []):
            notes.append(f"mặc định {field['default']}")
        param = {"name": name, "type": kind, "required": name in required,
                 "description": "; ".join(note for note in notes if note)}
        if kind == "array":
            element = _inline(field.get("items", {}), schema.get("$defs", {}))
            param["items"] = _plain(element).get("type", "string")
            if param["items"] == "object":
                param["item_schema"] = element
        if field.get("enum"):
            param["enum"] = list(field["enum"])
        params.append(catalog.Param.model_validate(param).model_dump(exclude_none=True))
    return params


def expected() -> dict[Path, tuple[dict, dict]]:
    """For each tool file: (server.yaml content, tool file content) the code gives."""
    found = {}
    for skill, tool in served():
        server = registry.folder_of(skill.id).name if skill else core_tools.SERVER
        path = catalog.MCP_ROOT / server / catalog.TOOLS_DIR / f"{tool.name}.yaml"
        head = ({"title": skill.name, "description": skill.summary, "external": False, "builtin": True} if skill else
                {"title": "BK-Agent", "description": "Công cụ của lõi app: tuần năm học, danh sách skill.", "external": True,
                 "builtin": True})
        found[path] = (head,
                       {"description": tool.description, "method": "POST", "endpoint": path_of(skill, tool),
                        "params": params_of(tool.arguments)})
    for skill, tool in registry.draft_api_tools():  # write tools: each draft confirmed on the MCP page (M3)
        path = catalog.MCP_ROOT / registry.folder_of(skill.id).name / catalog.TOOLS_DIR / f"{tool.name}.yaml"
        found[path] = ({"title": skill.name, "description": skill.summary, "external": False, "builtin": True},
                       {"description": tool.description, "method": "POST", "endpoint": drafts.path_of(skill, tool),
                        "params": params_of(tool.arguments)})
    return found


def skill_heads() -> dict[Path, str]:
    """server.yaml of each skill's server → the skill id it names (``skill``: its SKILL.md and references/ are the
    server's MCP resources)."""
    return {catalog.MCP_ROOT / registry.folder_of(skill.id).name / catalog.SERVER_FILE: skill.id
            for skill in registry.SKILLS if (catalog.MCP_ROOT / registry.folder_of(skill.id).name).is_dir()}


def builtin_heads() -> set[Path]:
    """server.yaml of every server that comes with the app (each skill's, bk_agent): the MCP page cannot delete it.
    bk_memory has no generated tool; its ``builtin: true`` is written by hand."""
    return {path.parent.parent / catalog.SERVER_FILE for path in expected()} | set(skill_heads())


def differences() -> list[str]:
    problems = []
    for head in sorted(builtin_heads()):
        if head.is_file() and catalog._read_yaml(head).get("builtin") is not True:
            problems.append(f"{head.relative_to(catalog.MCP_ROOT.parent).as_posix()}: thiếu builtin: true")
    for head, skill_id in skill_heads().items():
        if head.is_file() and catalog._read_yaml(head).get("skill") != skill_id:
            problems.append(f"{head.relative_to(catalog.MCP_ROOT.parent).as_posix()}: skill khác {skill_id}")
    for path, (_, tool) in expected().items():
        relative = path.relative_to(catalog.MCP_ROOT.parent).as_posix()
        if not path.is_file():
            problems.append(f"{relative}: thiếu")
            continue
        saved = catalog._read_yaml(path)
        for key in ("method", "endpoint", "params"):
            if saved.get(key) != tool[key]:
                problems.append(f"{relative}: {key} khác code")
    return problems


def write(force: bool) -> list[str]:
    written = []
    for path, (server, tool) in expected().items():
        head = path.parent.parent / catalog.SERVER_FILE
        if not head.is_file():
            catalog._write_yaml(head, server)
            written.append(head)
        if force or not path.is_file():
            catalog._write_yaml(path, tool)
            written.append(path)
    for head, skill_id in skill_heads().items():
        data = catalog._read_yaml(head) if head.is_file() else {}
        if data and data.get("skill") != skill_id:
            catalog._write_yaml(head, {**data, "skill": skill_id})
            written.append(head)
    for head in sorted(builtin_heads()):
        data = catalog._read_yaml(head) if head.is_file() else {}
        if data and data.get("builtin") is not True:
            catalog._write_yaml(head, {**data, "builtin": True})
            written.append(head)
    return [item.relative_to(catalog.MCP_ROOT.parent).as_posix() for item in written]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="chỉ kiểm, không ghi")
    group.add_argument("--force", action="store_true", help="ghi lại mọi tệp tool từ code")
    options = parser.parse_args()
    if options.check:
        problems = differences()
        print("\n".join(problems) or "mcp_servers/ khớp với code.")
        return 1 if problems else 0
    written = write(options.force)
    print("\n".join(written) or "Không có tệp nào cần ghi.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
