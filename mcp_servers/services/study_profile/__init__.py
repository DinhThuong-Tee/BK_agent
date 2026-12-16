"""The study profile: the student's academic facts and saved schedule in data/private_graph.sqlite3. What each module
does; no code here. Moved from app/skill_runtime/study_profile/ on 2026-12-16 (docs/mcp_server_plan.md, bước 4b); the app
still imports it (profile reads and writes, calendar mirroring, registration checks).

- ``private_graph``: the evidence-labelled graph store (facts, indexed documents, schedule, conflicts).
- ``profile_query``: reading it (nodes matching a query, the profile table, deadlines due soon).
- ``course_checks``: prerequisites, grades and the credit limit of a registration against the facts.
- ``schedule_times``: when a saved event takes place (occurrences in a window).
"""
