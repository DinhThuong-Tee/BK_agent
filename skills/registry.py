"""The built-in skills, collected from each ``app/skill_runtime/<folder>/skill.py`` (contract: app/core/skills/api.py).

A skill is a folder ``skills/<folder>/``: ``SKILL.md`` (required; its YAML front matter holds the name, the
description, the command and the intent-prompt lines, read here into the declarations; its body says the steps and
tools). The description's first line is a one-sentence summary (Skills page, persona prompt); the rest says when to use
the skill ("Dùng khi:") and when not ("Không dùng khi:", each case ending "→ <the right skill's name>"); the intent
prompt gets all of it. ``references/cau_hoi_mau.md`` (examples that belong to the skill and ones that do not, for the
intent prompt). The code is not in the folder (step 4g, docs/mcp_server_plan.md): reusable reads are tools of the MCP
server ``mcp_servers``, and what the app runs is ``app/skill_runtime/<folder>/`` (``skill.py`` = ``SKILL = Skill(...)``,
code wiring only).
Adding a skill: create that folder and ``app/skill_runtime/<folder>/skill.py``, and list its ``SKILL`` in ``SKILLS``
below.
``title`` in the front matter, when given, is the name people see (``name`` is then the skill's id).
Display order on the Skills page is the order below. ``validate()`` runs at import and refuses duplicate IDs,
an action owned by two skills, an unknown ``requires`` entry, a route that is not a callable KEYWORD route,
two routes in the same (stage, order) slot, or an agent tool name declared twice.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import yaml

from app.core.skills.api import AgentTool, IntentLine, Route, Skill, Stage, ToolArguments
from app.skill_runtime.academic_progress.skill import SKILL as ACADEMIC_PROGRESS
from app.skill_runtime.academic_registration.skill import SKILL as ACADEMIC_REGISTRATION
from app.skill_runtime.connections.skill import SKILL as CONNECTIONS
from app.skill_runtime.custom_skills.skill import SKILL as CUSTOM_SKILLS
from app.skill_runtime.document_reader.skill import SKILL as DOCUMENT_READER
from app.skill_runtime.exam_planning.skill import SKILL as EXAM_PLANNING
from app.skill_runtime.personal_calendar.skill import SKILL as PERSONAL_CALENDAR
from app.skill_runtime.student_qa.skill import SKILL as STUDENT_QA
from app.skill_runtime.student_requests.skill import SKILL as STUDENT_REQUESTS
from app.skill_runtime.student_workflows.skill import SKILL as STUDENT_WORKFLOWS
from app.skill_runtime.study_profile.skill import SKILL as STUDY_PROFILE
from app.skill_runtime.study_projects.skill import SKILL as STUDY_PROJECTS
from app.skill_runtime.timetable_lookup.skill import SKILL as TIMETABLE_LOOKUP
from app.skill_runtime.wayfinding.skill import SKILL as WAYFINDING

STORE = Path(__file__).resolve().parent
EXAMPLES = "references/cau_hoi_mau.md"
EXAMPLE_SECTIONS = {"## Thuộc skill này": "vi_du_dung", "## Không thuộc skill này": "vi_du_khong_dung"}


class RegistryError(ValueError):
    """A skill declaration the registry refuses (raised, not asserted, so ``python -O`` keeps the check)."""


def folder_of(skill_id: str) -> Path:
    return STORE / skill_id.replace("-", "_")


def read_entry(folder: Path) -> dict:
    """SKILL.md's front matter plus the examples of references/cau_hoi_mau.md (``vi_du_dung`` / ``vi_du_khong_dung``)."""
    text = (folder / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    if not text.startswith("---\n") or "\n---\n" not in text[3:]:
        raise RegistryError(f"{folder.name}/SKILL.md has no YAML front matter between --- lines")
    entry = yaml.safe_load(text[4:text.index("\n---\n", 3)]) or {}
    examples = folder / EXAMPLES
    if examples.is_file():
        section = None
        for line in examples.read_text(encoding="utf-8").splitlines():
            if line.startswith("## "):
                section = EXAMPLE_SECTIONS.get(line.strip())
            elif section and line.startswith("- "):
                entry.setdefault(section, []).append(line[2:])
    return entry


def _described(skills: tuple[Skill, ...]) -> tuple[Skill, ...]:
    """The skills with their words from their SKILL.md; a folder without one, or a mismatched id, is refused."""
    described = []
    for skill in skills:
        folder = folder_of(skill.id)
        if not (folder / "SKILL.md").is_file():
            raise RegistryError(f"{skill.id}: {folder.name}/SKILL.md is missing")
        entry = read_entry(folder)
        if entry.get("id") != skill.id:
            raise RegistryError(f"{folder.name}/SKILL.md names id {entry.get('id')!r}, skill.py {skill.id!r}")
        for key in ("name", "description"):
            if not str(entry.get(key) or "").strip():
                raise RegistryError(f"{folder.name}/SKILL.md: {skill.id} has no {key}")
        for key in ("dung_khi", "khong_dung_khi"):  # folded into the description (owner, 2026-12-03)
            if key in entry:
                raise RegistryError(f"{folder.name}/SKILL.md: {key} is gone; write it in the description")
        description = str(entry["description"]).strip()
        if skill.model_invocable and not ("\nDùng khi:" in description and "\nKhông dùng khi:" in description):
            raise RegistryError(f"{folder.name}/SKILL.md: the description must say “Dùng khi:” and “Không dùng khi:”")
        described.append(replace(
            skill, name=entry.get("title") or entry["name"], description=description,
            intent_lines=tuple(IntentLine(item["order"], item["text"]) for item in entry.get("actions") or ())))
        ENTRIES[skill.id] = entry
    return tuple(described)


def _cases(entry: dict, key: str) -> list[str]:
    """A field written as one sentence or as a list of cases, as a list without blanks or end stops."""
    value = entry.get(key) or []
    items = [value] if isinstance(value, str) else list(value)
    return [str(item).strip().rstrip(".") for item in items if str(item).strip()]


ENTRIES: dict[str, dict] = {}  # SKILL.md entries (with their examples) by id, for the intent prompt


SKILLS: tuple[Skill, ...] = _described((
    STUDENT_QA, PERSONAL_CALENDAR, EXAM_PLANNING, ACADEMIC_REGISTRATION, TIMETABLE_LOOKUP, WAYFINDING, STUDENT_REQUESTS,
    STUDY_PROFILE, ACADEMIC_PROGRESS, STUDENT_WORKFLOWS, STUDY_PROJECTS, CONNECTIONS, CUSTOM_SKILLS, DOCUMENT_READER,
))
BY_ID = {skill.id: skill for skill in SKILLS}
BUILTIN_IDS = frozenset(BY_ID)

# Manifest IDs of the trusted-skill layer removed in Phase 2 (docs/improvement_plan.md); still reserved so no
# upload can take them.
LEGACY_TRUSTED_IDS = frozenset({
    "regulations-qa",      # was the manifest ID of student-qa
    "student-forms",       # was the manifest ID of student-requests
    "schedule-reminder",   # was the manifest ID of personal-calendar
    "study-projects",
    "study-profile",
})


def get(skill_id: str) -> Skill | None:
    return BY_ID.get(skill_id)


def reserved_ids() -> frozenset[str]:
    return BUILTIN_IDS | LEGACY_TRUSTED_IDS


def skill_index() -> tuple[tuple[str, str, str], ...]:
    """(id, name, summary) of every skill: what the agent loop sees before it opens one with ``skill_view``."""
    return tuple((skill.id, skill.name, skill.summary) for skill in SKILLS)


def agent_skill_entries() -> tuple[dict, ...]:
    """The skills the agent loop's model may choose (docs/agent_main_path_plan.md 5c): id, name, the one-line summary,
    its «Không dùng khi» list, the command and the skill's own tool names. «Dùng khi» and the steps are not here: the
    model reads them with ``skill_view`` (``skill_document``), as in Hermes Agent. A command-only skill is listed only
    when it offers tools or is an ``agent_guide``; the loop never gets one of its commands to run."""
    return tuple({"id": skill.id, "name": skill.name, "summary": skill.summary, "not_for": skill.not_for,
                  "command": ENTRIES[skill.id].get("lenh"), "tools": [tool.name for tool in skill.agent_tools]}
                 for skill in SKILLS if skill.model_invocable or skill.agent_tools or skill.agent_guide)


def skill_files(skill_id: str) -> tuple[str, ...]:
    """The files under the skill's ``references/`` that ``skill_document`` serves, as ``references/<name>``."""
    folder = folder_of(skill_id) / "references"
    if skill_id not in BY_ID or not folder.is_dir():
        return ()
    return tuple(sorted(f"references/{path.name}" for path in folder.iterdir()
                        if path.is_file() and path.suffix in {".md", ".txt", ".yaml", ".json"}))


def skill_document(skill_id: str, file: str | None = None) -> str:
    """The skill's description (when to use it) and the body of its SKILL.md, or one of ``skill_files``.
    Only names from those lists are read: no path the caller writes reaches the disk."""
    if skill_id not in BY_ID:
        raise KeyError(skill_id)
    if file is None:
        text = (folder_of(skill_id) / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
        body = text[text.index("\n---\n", 3) + len("\n---\n"):].strip()
        return f"Mô tả (khi nào dùng):\n{BY_ID[skill_id].description}\n\n{body}"
    if file not in skill_files(skill_id):
        raise KeyError(file)
    return (folder_of(skill_id) / file).read_text(encoding="utf-8").strip()


def public_catalog() -> list[dict[str, object]]:
    """The built-in skills as the Skills page lists them."""
    return [skill.catalogue_entry() for skill in SKILLS]


# The Skills page's folder view (web/src/skills/): the files of a skill's folder, read only, and the ZIP of them.
# Every part of the folder is listed and served (owner, 2026-12-11; this replaces the decision of 2026-12-04 and
# 2026-12-08 that built-in skills show no code); since 4g a folder holds no code, only SKILL.md and references/. Only caches, hidden files and empty __init__.py files
# are left out (``walk_files``, ``viewable``).
VIEW_SUFFIXES = frozenset({".md", ".txt", ".yaml", ".yml", ".json", ".py", ".js", ".ts", ".ps1", ".sh", ".toml",
                           ".csv", ".html", ".css"})
VIEW_MAX_BYTES = 512 * 1024


def walk_files(root: Path):
    """(relative path, size) of the files under ``root``: caches, ``.pyc``, hidden files and folders, links and anything
    that resolves outside ``root`` are left out. Shared with the folder view of uploaded skills."""
    root = root.resolve()
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if (path.is_symlink() or not path.is_file() or path.suffix == ".pyc"
                or any(part == "__pycache__" or part.startswith(".") for part in relative.parts)):
            continue
        if not path.resolve().is_relative_to(root):
            continue
        yield relative, path.stat().st_size


def viewable(relative: Path, size: int) -> bool:
    """Whether the folder view lists a file of a skill's folder (``walk_files`` already left out caches and hidden
    files): every file but an empty ``__init__.py``, which has nothing to show."""
    return not (relative.name == "__init__.py" and size == 0)


def skill_folders() -> tuple[str, ...]:
    """The folders under ``skills/`` (caches and hidden folders left out): each must be a skill of ``SKILLS``."""
    return tuple(sorted(path.name for path in STORE.iterdir()
                        if path.is_dir() and path.name != "__pycache__" and not path.name.startswith(".")))


def folder_listing(skill_id: str) -> tuple[dict[str, object], ...]:
    """The files of the skill's folder as the folder view lists them (``viewable``), each with its POSIX path inside
    the folder, its size and whether the view can show its text (``text``: a small document or code file)."""
    if skill_id not in BY_ID:
        raise KeyError(skill_id)
    files = [{"path": relative.as_posix(), "size": size,
              "text": relative.suffix.lower() in VIEW_SUFFIXES and size <= VIEW_MAX_BYTES}
             for relative, size in walk_files(folder_of(skill_id)) if viewable(relative, size)]
    return tuple(sorted(files, key=lambda item: str(item["path"])))


def folder_text(skill_id: str, file: str) -> dict[str, str]:
    """One text file of ``folder_listing`` as ``{"content"}``; KeyError for a binary or large file or any other name.
    Only names from that list are read: no path the caller writes reaches the disk."""
    entry = next((item for item in folder_listing(skill_id) if item["path"] == file), None)
    if entry is None or not entry["text"]:
        raise KeyError(file)
    text = (folder_of(skill_id) / file).read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    return {"content": text}


def folder_entry(skill_id: str) -> dict[str, object]:
    """The heading of the folder view: id, name, summary, command, the folder's name under ``skills/`` and the path the
    page shows (``root``)."""
    skill = BY_ID[skill_id]
    folder = folder_of(skill.id).name
    return {"id": skill.id, "name": skill.name, "description": skill.summary,
            "command": ENTRIES[skill.id].get("lenh"), "folder": folder, "root": f"skills/{folder}/"}


def skill_summaries() -> tuple[tuple[str, str, str | None], ...]:
    """(name, summary, command) of every skill, in catalogue order: the "Kỹ năng" list of the persona prompt."""
    return tuple((skill.name, skill.summary, ENTRIES[skill.id].get("lenh")) for skill in SKILLS)


def keyword_routes() -> tuple[Route, ...]:
    """Every skill's keyword routes, in the order they are tried."""
    routes = [route for skill in SKILLS for route in skill.routes if route.stage == Stage.KEYWORD]
    return tuple(sorted(routes, key=lambda route: (route.stage, route.order)))


def action_owners() -> dict[str, str]:
    """Intent action -> owning skill ID."""
    return {action.name: skill.id for skill in SKILLS for action in skill.actions}


def task_actions() -> tuple:
    return tuple(action for skill in SKILLS for action in skill.actions)


def task_action(name: str):
    return next((action for action in task_actions() if action.name == name), None)


def agent_mixins() -> tuple[type, ...]:
    """The skills' TaskAgent mixins, in catalogue order (earlier ones win a name clash)."""
    return tuple(skill.agent_mixin for skill in SKILLS if skill.agent_mixin is not None)


def agent_tools() -> tuple[AgentTool, ...]:
    """Every skill's agent tools, in catalogue order; a name two skills declare is refused at import."""
    return tuple(tool for skill in SKILLS for tool in skill.agent_tools)


def agent_tool_folders() -> dict[str, str]:
    """{agent tool name: its skill's folder}: the MCP server of that skill is mcp_servers/<folder>/ (M4)."""
    return {tool.name: folder_of(skill.id).name for skill in SKILLS for tool in skill.agent_tools}


def api_tools() -> tuple[tuple[Skill, AgentTool], ...]:
    """(skill, tool) of every skill's HTTP API tool (``Skill.api_tools``), in catalogue order: served at
    POST /v1/tools/<skill id>/<tool name> and wrapped by mcp_servers/<folder>/tools/<tool name>.yaml."""
    return tuple((skill, tool) for skill in SKILLS for tool in skill.api_tools)


def draft_api_tools() -> tuple[tuple[Skill, AgentTool], ...]:
    """(skill, tool) of every drafting tool offered over MCP (``Skill.draft_api_tools``): served at
    POST /v1/drafts/<skill id>/<tool name>, each draft confirmed on the MCP page."""
    return tuple((skill, tool) for skill in SKILLS for tool in skill.draft_api_tools)


def intent_actions() -> tuple[str, ...]:
    """Every intent action, in the order the prompt's JSON enum lists them."""
    return tuple(action.name for action in sorted((a for skill in SKILLS for a in skill.actions), key=lambda a: a.order))


def intent_skill_text() -> str:
    """The "Các skill" block of the intent prompt: each skill's description (SKILL.md) and examples (references/).

    Command-only skills (``model_invocable=False``) are left out: the model cannot pick them."""
    blocks = []
    for skill in (skill for skill in SKILLS if skill.model_invocable):
        entry = ENTRIES[skill.id]
        lines = [f"## {skill.name}" + (f" (lệnh {entry['lenh']})" if entry.get("lenh") else ""), skill.description]
        if _cases(entry, "vi_du_dung"):
            lines.append("Ví dụ thuộc skill này: " + " | ".join(f"“{text}”" for text in _cases(entry, "vi_du_dung")))
        if _cases(entry, "vi_du_khong_dung"):
            lines.append("Ví dụ không thuộc: " + " | ".join(_cases(entry, "vi_du_khong_dung")))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def intent_action_text() -> str:
    """The "Các action:" block of the intent prompt, from every skill's lines."""
    return "\n".join(line.text for line in sorted((l for skill in SKILLS for l in skill.intent_lines), key=lambda l: l.order))


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise RegistryError(message)


def validate() -> None:
    _check(len(BY_ID) == len(SKILLS), "duplicate skill id")
    # The Skills page lists the folders of skills/: a folder that is no skill (no SKILL.md, not in SKILLS) is refused.
    unknown = set(skill_folders()) - {folder_of(skill.id).name for skill in SKILLS}
    _check(not unknown, f"skills/{', skills/'.join(sorted(unknown))}: a folder of skills/ must be a skill with a "
                        "SKILL.md, listed in SKILLS")
    owners: dict[str, str] = {}
    slots: dict[tuple[int, int], str] = {}
    action_orders: dict[int, str] = {}
    line_orders: dict[int, str] = {}
    tool_names: dict[str, str] = {}
    for skill in SKILLS:
        for action in skill.actions:
            _check(action.name not in owners, f"action {action.name} owned by {owners.get(action.name)} and {skill.id}")
            owners[action.name] = skill.id
            _check(action.order not in action_orders, f"action order {action.order} used twice")
            action_orders[action.order] = action.name
        for tool in skill.agent_tools:
            _check(tool.name not in tool_names, f"agent tool {tool.name} offered by {tool_names.get(tool.name)} and {skill.id}")
            tool_names[tool.name] = skill.id
            _check(isinstance(tool.arguments, type) and issubclass(tool.arguments, ToolArguments),
                   f"agent tool {tool.name}: arguments must be a ToolArguments model")
            # A draft ends the run in the TaskAgent's confirmation card: it never writes the answer itself.
            _check(not (tool.drafts and tool.answer), f"agent tool {tool.name}: a drafting tool cannot write the answer")
            # A command-only skill waits for a paid eval before the model may pick it (Skill.model_invocable).
            _check(skill.model_invocable or tool.main_path_only,
                   f"agent tool {tool.name}: {skill.id} is command only, so the tool must be main_path_only")
        api_names = [tool.name for tool in skill.api_tools]
        _check(len(api_names) == len(set(api_names)), f"{skill.id} declares an API tool twice")
        for tool in skill.api_tools:
            _check(isinstance(tool.arguments, type) and issubclass(tool.arguments, ToolArguments),
                   f"API tool {tool.name}: arguments must be a ToolArguments model")
            # An API only reads: a draft ends in a chat card the student confirms, which an HTTP caller never sees.
            _check(not tool.drafts, f"API tool {tool.name} of {skill.id} drafts; only reading tools are an API")
        draft_names = [tool.name for tool in skill.draft_api_tools]
        _check(len(draft_names) == len(set(draft_names)) and not set(draft_names) & set(api_names),
               f"{skill.id} declares an MCP tool name twice")
        for tool in skill.draft_api_tools:
            _check(tool.drafts and not tool.uses_context and isinstance(tool.arguments, type)
                   and issubclass(tool.arguments, ToolArguments),
                   f"draft API tool {tool.name} of {skill.id}: a drafting tool without context, ToolArguments arguments")
            # Mail goes only through mail_send.py prepare -> «Xác nhận gửi» -> confirm (CLAUDE.md).
            _check(skill.id != "student-requests", f"draft API tool {tool.name}: no mail or request form over MCP")
        for line in skill.intent_lines:
            _check(line.order not in line_orders, f"intent line order {line.order} used twice")
            line_orders[line.order] = skill.id
        if not skill.model_invocable:
            # Keyword routes are allowed: they are code, not the model (wayfinding: "chỉ đường đến D9 …").
            _check(not skill.actions and not skill.intent_lines,
                   f"{skill.id} is command only and cannot declare intent actions or prompt lines")
        for needed in skill.requires:
            _check(needed in BY_ID, f"{skill.id} requires unknown skill {needed}")
        for route in skill.routes:
            # Only keyword routes are dispatched (keyword_routes); a route at another stage would never run.
            _check(route.stage == Stage.KEYWORD, f"{skill.id} declares a route at {route.stage.name}; only KEYWORD routes run")
            _check(callable(route.respond), f"{skill.id} route {route.order} has no respond")
            slot = (int(route.stage), route.order)
            _check(slot not in slots, f"route slot {slot} used by {slots.get(slot)} and {skill.id}")
            slots[slot] = skill.id

validate()
