"""The logic the MCP server's tools run, one package per domain (docs/mcp_server_plan.md). What each package
does; no code here.

- ``wayfinding``: places, walking graph, house-number addresses, directions text, route image, the next saved
  class (moved from app/skill_runtime/wayfinding/ on 2026-12-16; the app still imports it for its keyword route,
  show_directions, the walk between classes and the saved timetable).
- ``study_profile``: the private study graph, its reads, the registration checks and event occurrences (moved from
  app/skill_runtime/study_profile/ on 2026-12-16).
- ``timetable_lookup``: the timetable file lookup, the saved classes of a day or week, and their comparison (moved
  from app/skill_runtime/timetable_lookup/ on 2026-12-16).
- ``academic_progress``: the CPA estimate from the saved grades (moved from app/skill_runtime/academic_progress/).
- ``academic_registration``: the term's timetable files and the clash-free class planning (moved from
  app/skill_runtime/academic_registration/).
- ``personal_calendar``: the event shape, the offline event grammar and the .ics file (moved from
  app/skill_runtime/personal_calendar/; the calendar store and its worker stay in the app).
- ``document_reader``: reading text from an image (moved from app/skill_runtime/document_reader/).

A service is plain functions over data: no MCP, no HTTP, no print (``document_reader.ocr`` still raises
FastAPI's ``HTTPException``, moved as it was). Tools in ``mcp_servers/tools/`` call it.
"""
