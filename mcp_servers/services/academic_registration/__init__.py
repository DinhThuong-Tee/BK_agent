"""Registration planning from the term's timetable file. What each module does; no code here. Moved from
app/skill_runtime/academic_registration/ on 2026-12-16 (docs/mcp_server_plan.md, bước 4c); the drafts and the portal
steps (Playwright) stay in the app.

- ``timetable``: the term's timetable files in data/tkb (.xlsx, .csv), read and cached by the file's change time.
- ``class_table``: class rows, meetings and clashes, and the clash-free choice of classes with the student's wishes.
"""
