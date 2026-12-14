"""Conversational tasks: intent extraction, drafts, confirmation, receipts.

- ``task_agent``: TaskAgent, the task state machine assembled from the skills' mixins.
- ``intents``: the intent model (prompt ``intent_prompt.txt``) and validation of what it extracts.
- ``helpers``: shared response and calendar-event helpers.
- ``memory``: bounded task snapshots (facts and pending work, never credentials).
- ``gate``: skip the intent model for a plain question in a quiet chat.
- ``session_locks``: one lock per chat session.
- ``advisory_memory``: what a regulations answer leaves for the next turn (dates, sources, topic), a TaskAgent mixin.

Import the module you need; this package re-exports nothing.
"""
