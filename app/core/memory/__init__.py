"""The agent's memory, after Hermes Agent's (docs/memory.md; code adapted from T:\\~\\ref\\hermes-agent, MIT).

- ``threats``: the injection / exfiltration scan every memory write passes (Hermes ``tools/threat_patterns.py``).
- ``store``: ``USER.md`` / ``MEMORY.md`` in ``data/memories/``: bounded entries, batch add/patch/remove, the frozen
  snapshot a conversation's prompts carry, the deletions a background review proposes (Hermes
  ``tools/memory_tool_store.py``).
- ``tool``: the agent's ``memory`` and ``session_search`` tools (Hermes ``tools/memory_tool.py``,
  ``tools/session_search_tool.py``).
- ``context``: the conversation the writing models read: a summary of the older turns and the recent ones verbatim,
  compacted after a turn once it grows (Hermes ``agent/context_compressor.py``).
- ``recall``: with every message, the notes newer than the snapshot that bear on it (no model call).
- ``review``: every few turns, a background pass that saves what is worth remembering (Hermes
  ``agent/background_review.py``).
- ``routes``: the «Bộ nhớ» API of the «Cá nhân hóa» page.
"""
