"""Chat turns: the POST /v1/chat pipeline and what runs in front of the agent loop.

- ``api``: routing priority of one turn (a password, /hoi, project chat, small talk, the agent loop).
- ``routes``: the /v1/chat HTTP and stream endpoints.
- ``commands``: the one fixed command, /hoi (regulations answer with sources), run in code.
- ``main_path``: the turn's intent in code, then the agent loop.
- ``dispatcher``: matches the skills' keyword routes (Stage.KEYWORD); ``route_hint``: the hint they give the model.
- ``follow_up``: follow-up questions borrow the previous regulations question's topic.
- ``quick_replies``: buttons for the replies an answer asks the student to type.

Import the module you need (``from app.core.chat import api as chat_api``); this package re-exports nothing.
"""
