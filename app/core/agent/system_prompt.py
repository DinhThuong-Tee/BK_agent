"""System-prompt assembly, after Hermes Agent's ``agent/system_prompt.py`` (docs/system_prompt.md).

Every model that writes text the student reads gets ``build_system_prompt(system_message)``: the caller's own rules
for the turn are the ``system_message``, as in Hermes. The agent loop's decision model (``runtime.decide``) gets ``build_system_prompt(build_decision_system_message(), valid_tool_names=...)``:
with tool names the skills index and the days table are added, as Hermes adds its skills index only when the agent
has skill tools. The other JSON classifiers keep their own prompts.

Three tiers joined with a blank line, in Hermes's order, stable first so a provider's prefix cache can reuse the
long start and what changes most comes last:

- ``stable``: identity (``data/SOUL.md`` or ``DEFAULT_AGENT_IDENTITY``), then the guidance sections (skills,
  how to work, limits and safety, answer style). The same for every call until SOUL.md, persona.yaml or a skill changes.
- ``context``: the caller's ``system_message`` under «Nhiệm vụ của lượt này» (for the agent: the decision protocol and
  the tool catalogue).
- ``volatile``: the skills index (agent only), «Skill mở rộng» (the enabled user skills that passed the
  screening, the ones shipped with the app marked; agent only, installed at run time), «Về sinh viên» (the «Cá nhân hóa»
  settings), «Trí nhớ» (the conversation's frozen snapshot of USER.md / MEMORY.md), the date line, and last the days
  table (agent only; Hermes's runtime environment block).

Patch points: tests replace ``prompt_builder.SOUL_FILE``, ``personalization.prompt_block`` and
``memory_store.format_for_system_prompt``; this module looks them up through their modules on every call.

Within one agent run (``turn_cache``, opened by ``runtime.run``) the ``stable`` tier, the decision's system message
and the tool catalogue are built once and reused by every decision and by the answer (2026-12-16): the same bytes
each time, so the provider's prefix cache serves them, and no tool schema is rebuilt per step. The ``volatile`` tier
is built on every call (a memory write in the run shows from the next step). Outside a run nothing is kept.
"""
from __future__ import annotations

import json
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime

from app.core.agent import mcp_discovery, mcp_tools
from app.core.agent import prompt_builder as _pb
from app.core.agent import tools as agent_tools
from app.core.clock import LOCAL_TZ
from app.core.memory import recall as memory_recall
from app.core.memory import skill_lessons
from app.core.memory import store as memory_store
from app.core.persona import personalization
from app.core.skills import bridge as skill_bridge

logger = logging.getLogger(__name__)

_turn_parts: ContextVar[dict | None] = ContextVar('system_prompt_turn_parts', default=None)


@contextmanager
def turn_cache():
    """Keep the parts that do not change within one agent run (module docstring) until the block ends."""
    token = _turn_parts.set({})
    try:
        yield
    finally:
        _turn_parts.reset(token)


def _kept(key: str, build):
    """``build()`` once per run inside ``turn_cache``, on every call outside it."""
    cache = _turn_parts.get()
    if cache is None:
        return build()
    if key not in cache:
        cache[key] = build()
    return cache[key]


def _join_tier(parts: list[str | None]) -> str:
    """Join non-empty parts with a blank line; None and blank entries are dropped."""
    return "\n\n".join(part.strip() for part in parts if part and part.strip())


def _identity_parts() -> tuple[list[str], bool]:
    """SOUL.md as the «Danh tính» body when it has text, else the default identity. Returns ``(parts, soul_loaded)``."""
    soul = _pb.load_soul_md()
    return [f"{_pb.IDENTITY_HEADING}\n{soul or _pb.default_agent_identity()}"], soul is not None


def _guidance_parts() -> list[str]:
    """The skills the app really has, then how to work, the limits and the answer style."""
    skills = f"{_pb.SKILLS_HEADING}\n{_pb.SKILLS_GUIDANCE}\n{_pb.skills_summary_text()}"
    return [skills, _pb.TASK_COMPLETION_GUIDANCE, _pb.SAFETY_GUIDANCE, _pb.RESPONSE_STYLE_GUIDANCE]


def _skills_prompt(valid_tool_names) -> str:
    """The skills index, only for a model that can open a skill (``skill_view``), as in Hermes."""
    if "skill_view" not in (valid_tool_names or ()):
        return ""
    rename = mcp_tools.renamer()  # MCP names (docs/mcp_plan.md M4)
    return f"{_pb.SKILLS_INDEX_HEADING}\n{_pb.build_skills_system_prompt(rename)}"


def _user_skills_prompt(valid_tool_names) -> str:
    """The student's own extension skills, right after the built-in ones; nothing when none is usable. A stranger wrote
    these words: each was screened (custom_skills/screening.py). A failure here never costs the student the turn."""
    if "use_user_skill" not in (valid_tool_names or ()):
        return ""
    try:
        lines, more = skill_bridge.user_skill_lines()
        if not lines:
            return ""
        rest = _pb.USER_SKILLS_MORE.format(count=more, tool=mcp_tools.presented("list_user_skills")) if more else ""
        return "\n".join(filter(None, (_pb.USER_SKILLS_HEADING, _pb.USER_SKILLS_NOTE, *lines, rest)))
    except Exception:  # noqa: BLE001
        logger.exception("user skills left out of the system prompt")
        return ""


def _environment_part(valid_tool_names, now: datetime) -> str:
    """The days to the end of next week, only for the agent loop (it has tools); last, like Hermes's environment."""
    if not valid_tool_names:
        return ""
    return f"{_pb.RUNTIME_ENVIRONMENT_HEADING}\n{_pb.build_environment_hints(now)}"


def _memory_parts() -> list[str]:
    """«Về sinh viên» (only when something is set), then «Trí nhớ» (only when memory is on and not empty), then «Ghi chú liên quan» (notes newer than the snapshot that match the message), then «Bài học khi dùng skill» (memory/skill_lessons.py, only when there are some)."""
    return [personalization.prompt_block(), memory_store.format_for_system_prompt(), memory_recall.block(),
            skill_lessons.prompt_block()]


def _system_message_part(system_message: str | None) -> str:
    return f"{_pb.SYSTEM_MESSAGE_HEADING}\n{(system_message or _pb.DEFAULT_SYSTEM_MESSAGE).strip()}"


def _timestamp_line(now: datetime) -> str:
    """Only the date, no time, so the prompt stays the same for the whole day (Hermes does the same)."""
    return f"Hôm nay là {now.strftime('%d/%m/%Y')} (giờ Việt Nam, UTC+7)."


def _stable_tier() -> str:
    stable_parts, _soul_loaded = _identity_parts()
    stable_parts.extend(_guidance_parts())
    return _join_tier(stable_parts)


def build_system_prompt_parts(system_message: str | None = None, now: datetime | None = None,
                              valid_tool_names=None) -> dict[str, str]:
    """The system prompt as three ordered tiers: ``stable``, ``context`` and ``volatile`` (module docstring)."""
    now = now or datetime.now(LOCAL_TZ)
    stable = _kept('stable', _stable_tier)
    context_parts = [_system_message_part(system_message)]
    volatile_parts = [_skills_prompt(valid_tool_names),
                      _kept('user_skills', lambda: _user_skills_prompt(valid_tool_names)), *_memory_parts(), _timestamp_line(now),
                      _environment_part(valid_tool_names, now)]
    return {"stable": stable, "context": _join_tier(context_parts),
            "volatile": _join_tier(volatile_parts)}


def build_system_prompt(system_message: str | None = None, now: datetime | None = None, valid_tool_names=None) -> str:
    """The full system prompt: the tiers stable -> context -> volatile, joined with a blank line. ``valid_tool_names``
    (the agent loop's tools) adds the skills index and the days table."""
    parts = build_system_prompt_parts(system_message, now, valid_tool_names)
    return "\n\n".join(part for part in (parts["stable"], parts["context"], parts["volatile"]) if part)


# --- The agent loop's decision model ---------------------------------------------------------------------------------
def _compact_schema(schema):
    """The JSON schema without what the model does not need to fill it: titles, ``additionalProperties: false`` (the
    arguments are checked with extra=forbid anyway), ``default: null`` and the ``null`` branch of an optional field."""
    if isinstance(schema, list):
        return [_compact_schema(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    out = {}
    for key, value in schema.items():
        if key == 'title' and isinstance(value, str) or key == 'additionalProperties' and value is False:
            continue
        if key == 'default' and value is None:
            continue
        out[key] = _compact_schema(value)
    branches = out.get('anyOf')
    if isinstance(branches, list) and {'type': 'null'} in branches:
        rest = [branch for branch in branches if branch != {'type': 'null'}]
        if len(rest) == 1:
            del out['anyOf']
            out = {**rest[0], **out}
    return out


def _catalog() -> dict:
    """The loop's tool catalogue (``agent_tools.catalog``), once per run inside ``turn_cache``."""
    return _kept('catalog', agent_tools.catalog)


def format_tools_for_system_message() -> str:
    """The tool catalogue: one line per tool with its compacted arguments schema."""
    lines = []
    for name, entry in _catalog().items():
        schema = json.dumps(_compact_schema(entry['parameters']), ensure_ascii=False, separators=(',', ':'),
                            sort_keys=True)
        ends = ' Kết thúc lượt.' if entry['terminal'] else ''
        lines.append(f"- {name}: {entry['description']}{ends}\n  arguments: {schema}")
    return '\n'.join(lines)


def build_decision_system_message() -> str:
    """The main path's system message for one decision (docs/agent_main_path_plan.md 5c): the decision protocol and
    the tool catalogue. The skills index and the days come in the volatile tier (``valid_tool_names``)."""
    protocol = _pb.PROTOCOL.replace(_pb.NO_TOOL, _pb.NO_TOOL_DISCOVERY) if mcp_discovery.enabled() else _pb.PROTOCOL
    return f"{protocol}\n\n## Danh mục tool\n{format_tools_for_system_message()}"


def build_decision_prompt(now: datetime | None = None) -> str:
    """The whole system prompt of one decision of the agent loop on the main path."""
    message = _kept('decision', build_decision_system_message)
    return build_system_prompt(message, now, valid_tool_names=set(_catalog()))
