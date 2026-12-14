"""Who the agent is and what it knows about the student (docs/system_prompt.md).

- ``identity``: the name, role and mission from config/persona.yaml, and small-talk replies (the system prompt itself
  is built in ``app/core/agent/system_prompt.py``).
- ``personalization``: the «Cá nhân hóa» settings (data/personalization.json).
- ``personalization_routes``: that page's API.
- ``student_wording``: how students word things, for the intent and answer models.

Import the module you need; this package re-exports nothing.
"""
