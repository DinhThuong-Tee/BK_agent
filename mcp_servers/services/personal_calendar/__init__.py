"""The calendar's pure parts. What each module does; no code here. Moved from app/skill_runtime/personal_calendar/ on
2026-12-16 (docs/mcp_server_plan.md, bước 4d); the calendar store, the drafts and the Google
copy stay in the app.

- ``models``: the event shape (``Lesson``), the offline ``ngày | giờ | giờ | nội dung`` grammar and ``is_class_event``.
- ``free_time``: free slots in a range of days from the busy intervals (for one session, or spread for an exam plan).
- ``given_events``: the classes an agent outside the app sends with a call, in the shape of saved events.
- ``ics``: the saved classes as an iCalendar file (RFC 5545); the app serves it at ``GET /v1/calendar/classes.ics``.
"""
