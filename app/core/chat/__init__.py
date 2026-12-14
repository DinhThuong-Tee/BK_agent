"""Chat turns: the POST /v1/chat pipeline and what runs in front of the intent model.

- ``api``: routing priority of one turn (small talk, fixed commands, pending drafts, keyword routes, tasks, regulations).
- ``routes``: the /v1/chat HTTP and stream endpoints.
- ``commands``: the one fixed command, /hoi (regulations answer with sources), run in code.
- ``dispatcher``: runs the skills' keyword routes (Stage.KEYWORD).
- ``follow_up``: follow-up questions borrow the previous regulations question's topic.
- ``quick_replies``: buttons for the replies an answer asks the student to type.

Import the module you need (``from app.core.chat import api as chat_api``); this package re-exports nothing.
"""
