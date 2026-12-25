"""Shape of the MCP server package: the core and the side API stand alone (no import of the app or the skills: the
server is its own process and reaches the app over HTTP only), no module over 700 lines, no print() to stdout
outside the developer scripts, and new_tool.py makes a folder the registry accepts."""
from __future__ import annotations

import ast
import re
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


# Server code (services/, tools/, not tests) may import skill runtime code only here, and the list only shrinks: skill
# folders hold no code (owner, 2026-12-16); what the skills still run in the app process (mixins, routes, workers) sits
# in app/skill_runtime/<skill>/ since 4g (docs/mcp_server_plan.md), and the server reads only these parts of it.
SKILL_CODE = ("skills", "app.skill_runtime")
SKILL_IMPORTS_LEFT = {
    # The calendar store stays in the app; these services read it.
    "services/wayfinding/next_class.py": {"app.skill_runtime.personal_calendar.calendar_store"},
    "services/personal_calendar/ics.py": {"app.skill_runtime.personal_calendar.calendar_store"},
    # task_registration is the TaskAgent's registration mixin; registered_class_events stays with it.
    "services/timetable_lookup/compare.py": {"app.skill_runtime.academic_registration.task_registration"},
    "services/timetable_lookup/lookup.py": {"app.skill_runtime.academic_registration.task_registration"},
}


def skill_imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module and not node.level and node.module.startswith(SKILL_CODE):
            found |= ({f"{node.module}.{alias.name}" for alias in node.names}
                      if node.module.endswith(".scripts") or node.module.count(".") == 2
                      and node.module.startswith("app.") else {node.module})
        elif isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names if alias.name.startswith(SKILL_CODE)}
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
    assert registry.names(trusted=False) == []  # closed to agents outside the app until its label opens it (D32)


def test_no_tool_sends_mail() -> None:
    """Mail goes only through the app's mail_send.py prepare → «Xác nhận gửi» → confirm (CLAUDE.md): no tool of this
    server is named for mail or reaches that code, the mail routes or a mail library."""
    for folder in (PACKAGE / "tools").iterdir():
        if not (folder / "tool.yaml").is_file():
            continue
        assert not re.search(r"mail|send|gui_thu", folder.name), folder.name
        for path in folder.rglob("*.py"):
            if "tests" not in path.parts:
                used = _imports_and_strings(path)
                assert not re.search(r"mail_send|smtplib|email\.|/v1/mail|gmail|message_rules", used, re.IGNORECASE), path


def _imports_and_strings(path: Path) -> str:
    """The modules a file imports and its string literals (docstrings left out), one per line."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                  if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body
                  and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            found += [f"{node.module}.{alias.name}" for alias in node.names]
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            found.append(node.value)
    return "\n".join(found)

