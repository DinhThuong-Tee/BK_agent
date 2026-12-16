"""Shape of the MCP server package: the core and the side API stand alone (no import of the app or the skills: the
server is its own process and reaches the app over HTTP only), no module over 700 lines, no print() to stdout
outside the developer scripts, and new_tool.py makes a folder the registry accepts."""
from __future__ import annotations

import ast
from dataclasses import replace
from pathlib import Path

from mcp_servers.core.config import Config
from mcp_servers.core.registry import load
from mcp_servers.scripts import new_tool

PACKAGE = Path(__file__).resolve().parents[1]
STANDALONE = ("core", "api", "server.py")
MODULE_LINES = 700


def modules(*parts: str) -> list[Path]:
    found = []
    for part in parts:
        path = PACKAGE / part
        found += [path] if path.is_file() else sorted(path.rglob("*.py"))
    return found


def imported(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module)
    return names


def test_core_never_imports_the_app_or_skills() -> None:
    bad = [f"{path.relative_to(PACKAGE)}: {name}" for path in modules(*STANDALONE) for name in imported(path)
           if name.split(".")[0] in ("app", "skills", "desktop")]
    assert not bad, bad


def test_no_module_over_the_cap() -> None:
    too_big = [path.name for path in PACKAGE.rglob("*.py") if path.read_text(encoding="utf-8").count("\n") > MODULE_LINES]
    assert not too_big, too_big


def test_no_print_outside_scripts() -> None:
    printing = []
    for path in modules("core", "api", "server.py", "tools"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "print":
                printing.append(str(path.relative_to(PACKAGE)))
    assert not printing, printing


def test_new_tool_makes_a_valid_folder(tmp_path) -> None:
    tools = tmp_path / "tools"
    template = Config().tools_dir / "_template"
    for source in template.rglob("*.tmpl"):
        target = tools / "_template" / source.relative_to(template)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    folder = new_tool.create("read_room", ["wayfinding"], tools_dir=tools)
    assert (folder / "tests" / "test_handler.py").is_file() and (folder / "__init__.py").is_file()
    registry = load(replace(Config(), tools_dir=tools, tools_package=None), env={})
    assert registry.names() == ["read_room"], registry.rejected
    assert registry.get("read_room").manifest.skills == ["wayfinding"]
