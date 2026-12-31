"""Import layering of the app, the route set, and the module attributes existing tests patch.

Five kinds of module (docs/lich_su/improvement_plan.md §2.6, Phase 4):

| Kind | May import |
|---|---|
| contracts   | contracts |
| platform    | contracts, platform |
| engine      | contracts, platform, engine |
| skill:<x>   | contracts, platform, engine, its own folder, and skills it declares in SKILL_REQUIRES |
| composition | anything (app wiring: main, web routes, chat API, skill registry) |

Imports that break these rules today are listed in KNOWN_VIOLATIONS. The list may only shrink: fix an import,
delete its line, lower MAX_KNOWN_VIOLATIONS. Never add a line; declare a skill dependency in SKILL_REQUIRES
instead when one skill really builds on another. The one deliberate exception is app.core.skills.bridge -> the
registry: the engine reads what skills declare (intent actions, prompt lines) through it, lazily, instead of
importing skills (Phase 4d of docs/lich_su/improvement_plan.md).
"""

from __future__ import annotations

import ast
import importlib
import re
from pathlib import Path
from unittest.mock import patch

from app.main import app

REPO = Path(__file__).resolve().parents[2]
PACKAGES = ("app", "skills")  # top-level packages checked here; app/skill_runtime/<skill>/ holds each skill's code

CONTRACTS = {"app.schemas", "app.core.skills.api", "mcp_servers.services.personal_calendar.models"}
PLATFORM = {f"app.core.{name}" for name in (
    "paths", "files", "download", "backup", "updates.feed", "updates.setup_program", "updates.opening", "updates.regulations", "updates.service", "diagnostics", "address", "settings", "pii", "codes", "clock", "session_guard", "routing_text", "timeutil", "school_calendar", "local_secrets",
    "http_guard", "entry", "plain_page", "oauth.state", "oauth.handoff", "oauth.clients", "desktop_events", "models.router", "models.client", "models.google_rule", "google_data",
    "models.ollama", "models.presets", "models.machine", "persona.personalization", "models.llm", "sqlite_db", "progress", "tracing", "links", "retention", "background_jobs",
    "persona.student_wording", "chat.quick_replies", "memory.threats", "memory.store",
    "mcp.catalog", "mcp.endpoints", "mcp.approvals", "mcp.protocol", "mcp.core_tools", "mcp.client", "mcp.remote", "mcp.remote_check", "mcp.registry", "mcp.server_link", "mcp.old_places", "win_job",
    "guardrails", "user_files", "memory.skill_lessons",
    "file_changes", "changed_lines", "recycle_bin", "masked_names", "file_copies",
    "documents.formats", "documents.new_word", "documents.office", "documents.ooxml", "documents.pdf", "documents.sheets", "documents.word_slides")} | {"app.chat_store", "app.chat_postgres"}
ENGINE = {f"app.core.{name}" for name in (
    "chat.dispatcher", "tasks.task_agent", "tasks.intents", "tasks.intent_schema", "tasks.calendar_rules", "tasks.helpers", "tasks.memory", "tasks.gate", "tasks.session_locks", "tasks.advisory_memory",
    "chat.follow_up", "chat.main_path", "chat.route_hint", "agent.runtime", "agent.tools", "agent.prompt_builder", "agent.system_prompt", "agent.answer", "agent.mcp_tools", "agent.mcp_discovery", "agent.file_tools", "agent.calls", "agent.card_claims", "agent.questions", "agent.read_cache", "agent.rest", "agent.run_end", "skills.bridge", "persona.identity",
    "memory.context", "memory.tool", "memory.review", "memory.recall", "memory.dreaming", "memory.skill_review")}
COMPOSITION = {"app.main", "app.web_routes", "app.core.about", "app.core.app_page", "app.core.idle", "app.core.source_copy", "app.core.checkup", "app.core.computer_files_routes", "app.core.chat.api", "app.core.chat.routes", "app.core.chat.commands",
               "app.core.models.routes", "app.core.persona.personalization_routes", "app.core.memory.routes", "app.core.mcp.routes", "app.core.mcp.server_page", "app.core.mcp.skill_api", "app.core.mcp.drafts",
               "skills.registry"}
PACKAGE_KINDS = {"contracts": "contracts", "db": "platform", "agent": "platform"}

# Skill folders that build on another skill. Keep it a DAG; the registry will own this list.
SKILL_REQUIRES = {
    "personal_calendar": {"connections", "study_profile"},
    "academic_registration": {"study_profile", "personal_calendar"},  # the draft names a clash with the saved calendar
    "academic_progress": {"study_profile", "academic_registration"},  # /tiendo reads QLĐT in its window
    "timetable_lookup": {"academic_registration", "wayfinding", "personal_calendar", "study_profile"},  # /homnay, /tkb xuất (.ics)
    "document_reader": {"study_projects"},
    "student_qa": {"study_projects"},  # its readers of Word and Excel, for the files of the school's pages (school_updates/files.py)
    "exam_planning": {"personal_calendar"},  # the plan's table is checked against its free slots (plan_check.py)
    "study_plan": {"personal_calendar"},
    "custom_skills": set(),
    "wayfinding": {"study_profile", "personal_calendar"},  # «lớp tiếp theo» reads the saved timetable
}


def kind(module: str) -> str | None:
    if module in CONTRACTS:
        return "contracts"
    if module in PLATFORM:
        return "platform"
    if module in ENGINE:
        return "engine"
    if module in COMPOSITION:
        return "composition"
    parts = module.split(".")
    if len(parts) >= 3 and parts[0] == "skills":
        return "skill:" + parts[1]
    if len(parts) >= 3 and parts[:2] == ["app", "skill_runtime"]:  # a skill's code, out of its folder since 4g
        return "skill:" + parts[2]
    if len(parts) >= 2 and parts[0] == "app":
        return PACKAGE_KINDS.get(parts[1])
    return None


def allowed(source_kind: str, target_kind: str) -> bool:
    if source_kind == "composition" or source_kind == target_kind:
        return True
    order = {"contracts": 0, "platform": 1, "engine": 2}
    if source_kind in order:
        return target_kind in order and order[target_kind] < order[source_kind]
    if source_kind.startswith("skill:"):
        if target_kind in order:
            return True
        if target_kind.startswith("skill:"):
            return target_kind[6:] in SKILL_REQUIRES.get(source_kind[6:], set())
    return False

KNOWN_VIOLATIONS = {
    tuple(line.split())
    for line in """app.core.skills.bridge skills.registry
app.skill_runtime.custom_skills.skills skills.registry""".splitlines()
}
MAX_KNOWN_VIOLATIONS = 2


def module_name(path: Path) -> str:
    name = ".".join(path.relative_to(REPO).with_suffix("").parts)
    return name.removesuffix(".__init__")


def is_module(name: str) -> bool:
    if name.split(".")[0] not in PACKAGES:
        return False
    path = REPO.joinpath(*name.split("."))
    return path.with_suffix(".py").is_file() or (path / "__init__.py").is_file()


def absolute_module(node: ast.ImportFrom, source: str | None, is_package: bool = False) -> str | None:
    """The absolute name a "from" import refers to; "from ..core import x" is resolved against ``source`` (F043)."""
    if not node.level:
        return node.module
    if source is None:
        return None
    parts = source.split(".") if is_package else source.split(".")[:-1]
    if node.level > 1:
        parts = parts[:-(node.level - 1)]
    if not parts:
        return None
    return ".".join([*parts, node.module] if node.module else parts)


def imported_modules(tree: ast.AST, source: str | None = None, is_package: bool = False) -> set[str]:
    """Include imports inside functions, relative imports and literal dynamic imports."""
    targets = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            targets.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = absolute_module(node, source, is_package)
            if module:
                # "from app.pkg import mod" imports the module app.pkg.mod, not the package.
                submodules = {f"{module}.{alias.name}" for alias in node.names if is_module(f"{module}.{alias.name}")}
                targets.update(submodules)
                if not submodules or module == "app":
                    targets.add(module)
        elif isinstance(node, ast.Call) and node.args:
            func = node.func
            dynamic = isinstance(func, ast.Name) and func.id == "__import__"
            dynamic |= (
                isinstance(func, ast.Attribute)
                and func.attr == "import_module"
            )
            if dynamic and isinstance(node.args[0], ast.Constant):
                if isinstance(node.args[0].value, str):
                    targets.add(node.args[0].value)
    return targets


def current_violations() -> tuple[set[tuple[str, str]], list[str]]:
    violations, unclassified = set(), []
    for path in sorted(path for package in PACKAGES for path in (REPO / package).rglob("*.py")):
        source = module_name(path)
        source_kind = kind(source)
        if source_kind is None:
            if path.name != "__init__.py":
                unclassified.append(source)
            continue
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for target in imported_modules(tree, source, path.name == "__init__.py"):
            target_kind = kind(target)
            if target_kind and not allowed(source_kind, target_kind):
                violations.add((source, target))
    return violations, unclassified


def test_import_layers() -> None:
    violations, unclassified = current_violations()
    assert not unclassified, f"Unclassified app modules (add them to a kind above): {unclassified}"
    assert not violations - KNOWN_VIOLATIONS, f"New layer violations: {sorted(violations - KNOWN_VIOLATIONS)}"
    assert len(KNOWN_VIOLATIONS) <= MAX_KNOWN_VIOLATIONS
    assert not KNOWN_VIOLATIONS - violations, (
        f"Fixed, delete from KNOWN_VIOLATIONS and lower the cap: {sorted(KNOWN_VIOLATIONS - violations)}")


def test_skill_requirements_form_a_dag() -> None:
    def visit(skill, path):
        assert skill not in path, f"cycle in SKILL_REQUIRES: {' -> '.join([*path, skill])}"
        for needed in SKILL_REQUIRES.get(skill, ()):
            visit(needed, [*path, skill])
    for skill in SKILL_REQUIRES:
        visit(skill, [])


def flat_routes(routes):
    """(method, path, route) in matching order, expanding included routers (FastAPI 0.150 keeps them lazy)."""
    for route in routes:
        inner = getattr(route, "original_router", None)
        if getattr(route, "path", None) is None and inner is not None:
            yield from flat_routes(inner.routes)
            continue
        for method in sorted(getattr(route, "methods", None) or ()):
            yield method, route.path, route


def test_no_route_is_shadowed_by_an_earlier_parametrised_route() -> None:
    """The route set itself is frozen by tests/golden/routes.txt; order only matters for shadowing."""
    seen = []
    for method, path, route in flat_routes(app.routes):
        for earlier_method, earlier_path, earlier in seen:
            regex = getattr(earlier, "path_regex", None)
            if earlier_method == method and "{" in earlier_path and "{" not in path and regex and regex.match(path):
                raise AssertionError(f"{method} {path} is unreachable behind {earlier_path}")
        seen.append((method, path, route))


def test_legacy_monkeypatch_lookup_points() -> None:
    """Freeze names patched by existing tests without invoking I/O."""
    main = importlib.import_module("app.main")
    chat_api = importlib.import_module("app.core.chat.api")
    chat_tasks = importlib.import_module("app.core.tasks.task_agent")
    project_documents = importlib.import_module("app.skill_runtime.study_projects.project_documents")
    project_store = importlib.import_module("app.db.repositories.project_store")
    runtime_service = importlib.import_module("app.skill_runtime.student_qa.runtime_service")
    skill_routes = importlib.import_module("app.skill_runtime.custom_skills.skill_routes")
    skills = importlib.import_module("app.skill_runtime.custom_skills.skills")

    assert main.agent is chat_api.agent is chat_tasks.agent
    assert main.service is chat_api.service is runtime_service.service
    assert chat_api.project_store is project_store
    assert skill_routes.skill_state is skills

    marker = object()
    with patch.object(chat_tasks, "now_local", marker):
        assert chat_tasks.TaskAgent.handle.__globals__["now_local"] is marker
    with patch.object(chat_tasks, "DEFAULT_CALENDAR_PROVIDER", "test-provider"):
        assert chat_tasks.agent.default_calendar_provider == "test-provider"
    with patch.object(skills, "DB_PATH", marker):
        assert skill_routes.skill_state.DB_PATH is marker
    with patch.object(skills, "SKILL_ROOT", marker):
        assert skill_routes.skill_state.SKILL_ROOT is marker
    with patch.object(skills, "log_skill_event", marker):
        assert skills.execute_skills.__globals__["log_skill_event"] is marker
    with patch.object(main.agent, "handle", marker):
        assert chat_api.agent.handle is marker
    with patch.object(main.service, "answer", marker):
        assert chat_api.service.answer is marker
    with patch.object(project_store, "project_for_session", marker):
        assert chat_api.project_store.project_for_session is marker


def test_relative_imports_are_resolved() -> None:
    """F043: a violation written as "from ..x import y" used to be read as the absolute module "x" and pass."""
    tree = ast.parse("from ..tasks import task_agent")
    assert "app.core.tasks.task_agent" in imported_modules(tree, "app.core.chat.api")
    tree = ast.parse("from ..custom_skills import skills\nfrom . import routing\nfrom .routing import match")
    targets = imported_modules(tree, "app.skill_runtime.custom_skills.skill_routes")
    assert {"app.skill_runtime.custom_skills.skills", "app.skill_runtime.custom_skills.routing"} <= targets
    package = imported_modules(ast.parse("from .skills import router"), "app.skill_runtime.custom_skills", is_package=True)
    assert "app.skill_runtime.custom_skills.skills" in package
