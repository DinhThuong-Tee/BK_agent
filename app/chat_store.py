"""Compatibility exports and mutable patch points for chat storage."""

from app.core.paths import HOME

DB_PATH = HOME / "data" / "chat.sqlite3"

from app.db.repositories.chat_store import (
    attachment_text, claim_receipt, compaction, connection, messages_after, put_compaction, conversations, delete_conversation,
    get_state, google_messages, label_conversation, messages_since, postgres_url, prune_receipts, purge_attachments, put_attachment, put_receipt, put_state,
    put_summary, receipt, record_exchange, responses_since, release_unfinished_receipt, search_messages, summary,
    request_fingerprint, time, transcript,
)

__all__ = [
    "DB_PATH", "attachment_text", "claim_receipt", "compaction", "connection", "messages_after", "put_compaction",
    "conversations", "delete_conversation", "get_state", "google_messages", "label_conversation", "messages_since", "postgres_url", "prune_receipts", "purge_attachments", "put_attachment",
    "put_receipt", "put_state", "put_summary", "receipt", "record_exchange", "responses_since",
    "release_unfinished_receipt", "search_messages", "summary", "request_fingerprint", "time", "transcript",
]
