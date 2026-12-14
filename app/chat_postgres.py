"""Compatibility exports for PostgreSQL chat storage."""

from app.db.repositories.chat_postgres import (
    attachment_text, claim_receipt, connection, conversations, delete_conversation,
    get_state, prune_receipts, put_attachment, put_receipt, put_state, receipt,
    record_exchange, release_unfinished_receipt, transcript,
)

__all__ = [
    "attachment_text", "claim_receipt", "connection",
    "conversations", "delete_conversation", "get_state", "prune_receipts", "put_attachment", "put_receipt",
    "put_state", "receipt", "record_exchange",
    "release_unfinished_receipt", "transcript",
]
