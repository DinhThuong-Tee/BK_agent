"""What every skill shares. Topic packages hold the engine; flat modules are small platform utilities.

Packages: ``chat`` (turn pipeline), ``tasks`` (TaskAgent), ``agent`` (agent loop), ``models`` (model router),
``persona`` (system prompt, personalization), ``skills`` (skill contract), ``oauth``.
Flat: settings, pii, codes, clock, timeutil, sqlite_db, local_secrets, http_guard, session_guard, routing_text,
progress, tracing, desktop_events, links. A flat module that grows becomes a package (see app/core/CLAUDE.md).
"""
