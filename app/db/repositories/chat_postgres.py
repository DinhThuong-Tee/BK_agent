"""PostgreSQL storage for local conversation state and transcripts."""
from __future__ import annotations

import json
import threading
import time
from contextlib import contextmanager
from app.db.runner import apply_migrations

_initialized: set[str] = set()
_schema_lock = threading.Lock()


def ensure_schema(conn, dsn: str) -> None:
    """Apply the migrations once per database per process, then commit (F088, F148).

    The tables live in app/db/migrations (0003 holds the ones the app uses); they used to be inline DDL here
    and in project_store, run outside the migration lock. Committing at once releases the advisory lock
    instead of holding it for the whole request.
    """
    if dsn in _initialized:
        return
    with _schema_lock:
        if dsn not in _initialized:
            apply_migrations(conn)
            conn.commit()
            _initialized.add(dsn)


@contextmanager
def connection(dsn: str):
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError("Cần cài psycopg[binary] để dùng CHAT_DATABASE_URL.") from exc
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        ensure_schema(conn, dsn)
        yield conn


def _text(value: str) -> str:
    """PostgreSQL TEXT cannot hold NUL, which SQLite accepts; drop it so the turn's transcript is still written (F133)."""
    return value.replace("\x00", "")


def _legacy_connection(dsn: str):
    # The old module is still the runtime patch point for connection().
    from app import chat_postgres
    return chat_postgres.connection(dsn)


def get_state(dsn, session):
    with _legacy_connection(dsn) as conn:
        row = conn.execute("SELECT state FROM chat_sessions WHERE id=%s", (session,)).fetchone()
    return json.loads(row[0]) if row else {"pending": None, "history": [], "listed": []}


def put_state(dsn, session, state):
    with _legacy_connection(dsn) as conn:
        conn.execute("""INSERT INTO chat_sessions(id, state) VALUES (%s, %s)
            ON CONFLICT(id) DO UPDATE SET state=EXCLUDED.state""",
            (session, json.dumps(state, ensure_ascii=False)))


def receipt(dsn, session, request):
    with _legacy_connection(dsn) as conn:
        return conn.execute("SELECT fingerprint, response FROM chat_receipts WHERE session=%s AND request=%s",
                            (session, request)).fetchone()


def claim_receipt(dsn, session, request, fingerprint):
    """Atomically claim a request without replacing an existing receipt."""
    with _legacy_connection(dsn) as conn:
        inserted = conn.execute(
            """INSERT INTO chat_receipts(session, request, fingerprint, response) VALUES (%s, %s, %s, NULL)
               ON CONFLICT(session, request) DO NOTHING RETURNING fingerprint, response""",
            (session, request, fingerprint),
        ).fetchone()
        if inserted:
            return True, inserted
        row = conn.execute(
            "SELECT fingerprint, response FROM chat_receipts WHERE session=%s AND request=%s", (session, request)
        ).fetchone()
        return False, row


def release_unfinished_receipt(dsn, session, request, fingerprint):
    with _legacy_connection(dsn) as conn:
        cursor = conn.execute(
            "DELETE FROM chat_receipts WHERE session=%s AND request=%s AND fingerprint=%s AND response IS NULL",
            (session, request, fingerprint),
        )
        return cursor.rowcount == 1


def put_receipt(dsn, session, request, fingerprint, response=None):
    with _legacy_connection(dsn) as conn:
        conn.execute("""INSERT INTO chat_receipts(session, request, fingerprint, response) VALUES (%s, %s, %s, %s)
            ON CONFLICT(session, request) DO UPDATE SET fingerprint=EXCLUDED.fingerprint,
            response=EXCLUDED.response""", (session, request, fingerprint,
            json.dumps(response, ensure_ascii=False) if response else None))


def prune_receipts(dsn, cutoff, keep_session="", keep_request=""):
    """Delete receipts claimed before ``cutoff`` (epoch seconds), except the one being claimed (F126)."""
    with _legacy_connection(dsn) as conn:
        cursor = conn.execute("""DELETE FROM chat_receipts WHERE created_at < to_timestamp(%s)
            AND NOT (session=%s AND request=%s)""", (cutoff, keep_session, keep_request))
        return cursor.rowcount


def responses_since(dsn, since):
    """Saved answers of the requests claimed at or after ``since`` (epoch seconds); see chat_store.responses_since."""
    with _legacy_connection(dsn) as conn:
        rows = conn.execute("""SELECT response FROM chat_receipts WHERE created_at >= to_timestamp(%s)
            AND response IS NOT NULL""", (float(since),)).fetchall()
    return [row[0] for row in rows]


def put_attachment(dsn, session, attachment, text):
    with _legacy_connection(dsn) as conn:
        conn.execute("DELETE FROM chat_attachments WHERE expires < %s", (time.time(),))
        conn.execute("INSERT INTO chat_attachments(id, session, text, expires) VALUES (%s, %s, %s, %s)",
                     (attachment, session, _text(text), time.time() + 3600))


def purge_attachments(dsn, now):
    """Delete expired attachment text; see chat_store.purge_attachments."""
    with _legacy_connection(dsn) as conn:
        return conn.execute("DELETE FROM chat_attachments WHERE expires < %s", (float(now),)).rowcount


def attachment_text(dsn, session, attachment):
    with _legacy_connection(dsn) as conn:
        row = conn.execute("""SELECT text FROM chat_attachments
            WHERE id=%s AND session=%s AND expires>%s""", (attachment, session, time.time())).fetchone()
    return row[0] if row else None



def record_exchange(dsn, session, request, question, response, hidden=False):
    with _legacy_connection(dsn) as conn:
        conn.execute("""INSERT INTO chat_messages(session, request, role, text, payload) VALUES (%s, %s, 'user', %s, %s)
            ON CONFLICT(session, request, role) DO NOTHING""",
            (session, request, _text(question), json.dumps({"hidden": True}) if hidden else None))
        conn.execute("""INSERT INTO chat_messages(session, request, role, text, payload)
            VALUES (%s, %s, 'assistant', %s, %s)
            ON CONFLICT(session, request, role) DO NOTHING""", (session, request, _text(response["answer"]),
            json.dumps(response, ensure_ascii=False)))


def transcript(dsn, session):
    with _legacy_connection(dsn) as conn:
        rows = conn.execute("""SELECT role, text, payload FROM chat_messages
            WHERE session=%s ORDER BY id""", (session,)).fetchall()
    from app.db.repositories.chat_store import transcript_entries  # here: chat_store imports this module lazily
    return transcript_entries(rows)


def conversations(dsn, limit=None, offset=0, project_id=None, standalone=False):
    """List saved conversations, the pinned ones first (order, filters and paging as in chat_store.conversations)."""
    where, params = "", []
    if project_id is not None:
        where = "WHERE first_message.session IN (SELECT session_id FROM study_sessions WHERE project_id=%s)"
        params.append(project_id)
    elif standalone:
        where = "WHERE first_message.session NOT IN (SELECT session_id FROM study_sessions)"
    with _legacy_connection(dsn) as conn:
        # LIMIT NULL is no limit in PostgreSQL.
        rows = conn.execute(f"""SELECT first_message.session, first_message.text, label.title, label.pinned_at
            FROM chat_messages AS first_message
            JOIN (SELECT session, MIN(id) FILTER (WHERE role='user') AS first_id,
                         MAX(id) AS last_id FROM chat_messages GROUP BY session) AS summary
              ON first_message.id=summary.first_id
            LEFT JOIN chat_labels AS label ON label.session=first_message.session
            {where}
            ORDER BY label.pinned_at DESC NULLS LAST, summary.last_id DESC
            LIMIT %s OFFSET %s""", (*params, None if limit is None else int(limit), int(offset))).fetchall()
    from app.db.repositories.chat_store import conversation_entry
    return [conversation_entry(*row) for row in rows]


def label_conversation(dsn, session, title, pinned):
    """Rename and/or pin (chat_store.label_conversation, which cleans ``title``)."""
    with _legacy_connection(dsn) as conn:
        if conn.execute("SELECT 1 FROM chat_messages WHERE session=%s LIMIT 1", (session,)).fetchone() is None:
            return False
        conn.execute("INSERT INTO chat_labels(session) VALUES (%s) ON CONFLICT DO NOTHING", (session,))
        if title is not None:
            conn.execute("UPDATE chat_labels SET title=%s WHERE session=%s", (_text(title) or None, session))
        if pinned is not None:
            conn.execute("UPDATE chat_labels SET pinned_at=CASE WHEN %s THEN now() END WHERE session=%s", (pinned, session))
    return True


def delete_conversation(dsn, session):
    """Delete one conversation's messages, state, receipts and attachment text in one transaction."""
    with _legacy_connection(dsn) as conn:
        removed = 0
        for statement in ("DELETE FROM chat_messages WHERE session=%s", "DELETE FROM chat_sessions WHERE id=%s",
                          "DELETE FROM chat_receipts WHERE session=%s", "DELETE FROM chat_attachments WHERE session=%s"):
            removed += conn.execute(statement, (session,)).rowcount
        conn.execute("DELETE FROM chat_labels WHERE session=%s", (session,))
    return removed > 0
