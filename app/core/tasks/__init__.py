"""Conversational tasks: typed intents, drafts, confirmation, receipts.

- ``task_agent``: TaskAgent, the task state machine assembled from the skills' mixins.
- ``intents``: code rules that read typed confirm, cancel and continue words, dates and choices.
- ``helpers``: shared response and calendar-event helpers.
- ``memory``: bounded task snapshots (facts and pending work, never credentials).
- ``gate``: a plain question or a request to act (the skill hint of the agent loop).
- ``session_locks``: one lock per chat session.
- ``advisory_memory``: what a regulations answer leaves for the next turn (dates, sources, topic), a TaskAgent mixin.

Import the module you need; this package re-exports nothing.
"""
