"""The engine's side of the skill contract.

- ``api``: the ``SKILL`` declaration every app/skill_runtime/<folder>/skill.py exports.
- ``bridge``: the one place the engine reads the skill registry, lazily.

Import the module you need; this package re-exports nothing.
"""
