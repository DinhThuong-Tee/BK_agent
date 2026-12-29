"""The one place the engine reads the skill registry (skills/registry.py), lazily.

The engine (agent loop, TaskAgent) must not import skills, but it needs what they declare: the intent actions,
the prompt's action lines, which TaskAgent method runs each action, and the mixins that provide those methods. The registry imports every skill, and skills import the engine, so the registry is
read at call time, not import time. tests/structure/test_architecture_imports.py lists this as the single engine ->
composition link.
"""
from __future__ import annotations

from functools import cache


@cache
def registry():
    from skills import registry as module
    return module


def intent_actions() -> tuple[str, ...]:
    return registry().intent_actions()


def skill_summaries() -> tuple[tuple[str, str, str | None], ...]:
    """(name, description, command) of every built-in skill, for the persona prompt (app.core.persona.identity)."""
    return registry().skill_summaries()


def skill_index() -> tuple[tuple[str, str, str], ...]:
    """(id, name, summary) of every built-in skill, for the agent loop's context."""
    return registry().skill_index()


def agent_skill_entries() -> tuple[dict, ...]:
    """The skills the agent loop's model may choose: id, name, summary, command, tools (agent/prompt_builder.py)."""
    return registry().agent_skill_entries()


def agent_guide(skill_id: str) -> bool:
    """Whether the skill's steps also go to the answer model (``Skill.agent_guide``)."""
    skill = registry().get(skill_id)
    return bool(skill and skill.agent_guide)


def answer_check(skill_id: str):
    """The check of an answer written by the skill's steps (``Skill.answer_check``), or None."""
    skill = registry().get(skill_id)
    return skill.answer_check if skill else None


def document_text(name: str, data: bytes) -> str:
    """The text of a document file, by the skill that reads them (``Skill.document_text``)."""
    read = next(skill.document_text for skill in registry().SKILLS if skill.document_text)
    return read(name, data)


def answer_frame(skill_id: str):
    """What the app decides itself in such an answer (``Skill.answer_frame``), or None."""
    skill = registry().get(skill_id)
    return skill.answer_frame if skill else None


def skill_files(skill_id: str) -> tuple[str, ...]:
    return registry().skill_files(skill_id)


def skill_document(skill_id: str, file: str | None = None) -> str:
    """A built-in skill's SKILL.md body, or one of its ``skill_files`` (the agent loop's ``skill_view``)."""
    return registry().skill_document(skill_id, file)


def keyword_routes():
    """The skills' keyword routes in dispatch order (app/core/chat/route_hint.py)."""
    return registry().keyword_routes()


def task_actions():
    return registry().task_actions()


def task_action(name: str):
    """The skill's declaration of an intent action (method, opens_task), or None."""
    return registry().task_action(name)


def skill_name(skill_id: str) -> str:
    skill = registry().get(skill_id)
    return skill.name if skill else skill_id


def action_owner(name: str) -> str | None:
    return registry().action_owners().get(name)


def agent_mixins() -> tuple[type, ...]:
    return registry().agent_mixins()


def agent_tools():
    """The skills' AgentTool declarations (app/core/skills/api.py), for the agent loop's catalogue."""
    return registry().agent_tools()


def user_skill_lines() -> tuple[tuple[str, ...], int]:
    """The student's enabled extension skills, screened, for the agent's system prompt: (lines, how many more)."""
    return registry().user_skill_lines()


def agent_tool_folders() -> dict[str, str]:
    """{agent tool name: its skill's folder}, the MCP server that may hold the tool's twin (docs/mcp_plan.md M4)."""
    return registry().agent_tool_folders()


def verbatim_api_tools() -> frozenset[tuple[str, str]]:
    """(skill id, tool name) of each ``Skill.api_tools`` entry whose result is shown as it is (``AgentTool.verbatim``)."""
    return frozenset((skill.id, tool.name) for skill, tool in registry().api_tools() if tool.verbatim)
