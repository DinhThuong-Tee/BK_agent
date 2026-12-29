"""The bounded agent loop (no agent framework; docs/framework_reuse.md section 1).

- ``runtime``: model -> validated tool -> observation loop; external writes stay in TaskAgent.
- ``tools``: typed allowlist of read-only tools and the calendar-draft terminal tool.
- ``system_prompt``: assembles the shared system prompt in three tiers (Hermes Agent's ``agent/system_prompt.py``).
- ``prompt_builder``: the prompt's text constants and the blocks built from data (Hermes's ``agent/prompt_builder.py``).
- ``answer``: the answer of a run that finishes on the main path.
- ``mcp_tools``: on the main path, the skills' tools by their MCP names, the MCP-only reading tools, and
  the ask-first tools of student and outside servers.
- ``mcp_discovery``: ``find_mcp_server`` / ``connect_mcp_server``, off unless ``MCP_DISCOVERY=true``.
- ``calls``: the «Cho phép một lần» card of an ask-first tool, and the student's answer to it.
- ``questions``: the main path's ``ask_user`` question card (human in the loop), its answers and their checks.
- ``read_cache``: the reads of the conversation's earlier questions, kept for its next ones.
- ``card_claims``: an answer that names a «Cho phép một lần» card no tool made: the run goes on and makes it.
- ``rest``: «làm nốt phần còn lại» after a run that ended at a card.

Import the module you need; this package re-exports nothing.
"""
