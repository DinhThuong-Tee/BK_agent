"""The code of the built-in skills, one package per skill folder (moved out of skills/<folder>/scripts/ in step 4g).

A skill folder (``skills/<folder>/``) holds only words: ``SKILL.md`` and ``references/``. What the app still runs for
a skill in its own process sits here as ``app/skill_runtime/<folder>/``: ``skill.py`` (``SKILL = Skill(...)``, the
contract in app/core/skills/api.py), the TaskAgent mixins, the routes, the workers and the agent tools. Reusable
read-only logic lives in the MCP server instead (``mcp_servers/services/<domain>/``) and is called through its tools
(docs/mcp_server_plan.md). The import layers treat ``app.skill_runtime.<folder>`` as that skill's own code
(tests/structure/test_architecture_imports.py).
"""
