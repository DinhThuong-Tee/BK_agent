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


# Server code (services/, tools/, not tests) may import skill code only here, and the list only shrinks: skill folders
# are to hold no code (owner, 2026-12-16), so the server must not run code that sits in one. Each entry goes when its
# skill's logic moves to services/ (docs/mcp_server_plan.md: academic_registration in 4c, personal_calendar in 4d).
SKILL_IMPORTS_LEFT = {
    "services/wayfinding/next_class.py": {"skills.personal_calendar.scripts.models",
                                          "skills.personal_calendar.scripts.telegram_calendar"},
    "services/wayfinding/transfers.py": {"skills.personal_calendar.scripts.models"},
    "services/timetable_lookup/compare.py": {"skills.academic_registration.scripts.task_registration",
                                             "skills.academic_registration.scripts.timetable",
                                             "skills.personal_calendar.scripts.models"},
    "services/timetable_lookup/lookup.py": {"skills.academic_registration.scripts.task_registration",
                                            "skills.academic_registration.scripts.timetable"},
    "services/timetable_lookup/saved_days.py": {"skills.personal_calendar.scripts.ics_export",
                                                "skills.personal_calendar.scripts.models"},
    # bước 4c: the tools first call the skills' code; it moves to services/ once the owner confirms (as 4a, 4b).
    "tools/estimate_progress/handler.py": {"skills.academic_progress.scripts.progress"},
    "tools/plan_classes/handler.py": {"skills.academic_registration.scripts.class_table",
                                      "skills.academic_registration.scripts.timetable"},
}


def skill_imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module and not node.level and node.module.startswith("skills"):
            found |= ({f"{node.module}.{alias.name}" for alias in node.names}
                      if node.module.endswith(".scripts") else {node.module})
        elif isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names if alias.name.startswith("skills")}
    return found


def test_server_code_imports_only_the_listed_skill_code() -> None:
    actual = {}
    for path in modules("services", "tools"):
        if "tests" in path.parts or path.name == "conftest.py":
            continue
        if names := skill_imports(path):
            actual[path.relative_to(PACKAGE).as_posix()] = names
    extra = {name: names - SKILL_IMPORTS_LEFT.get(name, set()) for name, names in actual.items()}
    assert not any(extra.values()), f"new skill code imported by the server: {extra}"
    gone = {name: names - actual.get(name, set()) for name, names in SKILL_IMPORTS_LEFT.items()}
    assert not any(gone.values()), f"remove these from SKILL_IMPORTS_LEFT, they are gone: {gone}"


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
