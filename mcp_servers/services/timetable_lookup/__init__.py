"""The timetable: the term's timetable files in data/tkb and the classes saved on this computer. What each module
does; no code here. Moved from app/skill_runtime/timetable_lookup/ on 2026-12-16 (docs/mcp_server_plan.md, bước 4b);
the app still imports it (keyword routes, refresh drafts, the compare reminder).

- ``lookup``: a class or a course looked up in the timetable file; days and weeks go to ``saved_days``.
- ``saved_days``: the saved classes of a day or a week, and the .ics export button.
- ``compare``: the saved classes against the term's file (changed time, room, weeks, cancelled).
"""
