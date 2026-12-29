"""Durable conversation tasks and request receipts, without account credentials."""
import hashlib
import json
import logging
import os
import re
import threading
import time
from contextlib import contextmanager

from app.core import google_data, guardrails
from app.core.routing_text import fold
from app.core.sqlite_db import open_db

logger = logging.getLogger(__name__)

# Receipts are replay protection only (a resent request_id gets its first answer instead of running twice); no
# client resends a request a month later, so they are dropped 30 days after they were claimed (F126).
RECEIPT_TTL_SECONDS = 30 * 24 * 3600
RECEIPT_PRUNE_EVERY_SECONDS = 3600
_last_receipt_prune = 0.0
_prune_lock = threading.Lock()


def _legacy_store():
    # Mutable DB_PATH, postgres_url and connection remain patchable here.
    from app import chat_store
    return chat_store


def request_fingerprint(request):
    """Keep default requests compatible with existing receipts while covering routing context."""
    payload = {"question": request.question, "attachment": str(request.attachment_id)}
    mode = str(request.mode)
    if mode != "auto":
        payload["mode"] = mode
    if request.project_id is not None:
        payload["project_id"] = str(request.project_id)
    if request.draft_id is not None:
        payload["draft_id"] = str(request.draft_id)
    # Added in Phase 5; only present for button presses, so older receipts keep their fingerprint.
    if getattr(request, "control", None):
        payload["control"] = request.control
    if getattr(request, "draft_hash", None):
        payload["draft_hash"] = request.draft_hash
    if getattr(request, "mcp_call", None) is not None:  # the answer to an mcp_call card (only on that button)
        payload["mcp_call"] = request.mcp_call.model_dump(mode="json")
    if getattr(request, "ask_user", None) is not None:  # the answer to an ask_user card (only on its Gửi / Bỏ qua)
        payload["ask_user"] = request.ask_user.model_dump(mode="json")
    if request.conversation:
        payload["conversation"] = request.conversation
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()


def postgres_url():
    return os.getenv("CHAT_DATABASE_URL", "").strip()


def _date_old_receipts(conn) -> None:
    """Receipts from before ``created_at`` existed get the time of the upgrade, so they are kept for another 30 days (F126)."""
    if "created_at" not in {row[1] for row in conn.execute("PRAGMA table_info(receipts)")}:
        conn.execute("ALTER TABLE receipts ADD COLUMN created_at REAL")
        conn.execute("UPDATE receipts SET created_at=?", (time.time(),))


def _index_old_messages(conn) -> None:
    """The session search index (docs/memory.md) of the messages written before it existed."""
    if conn.execute("SELECT 1 FROM chat_search LIMIT 1").fetchone() is None:
        rows = conn.execute("SELECT id, session, text FROM chat_messages").fetchall()
        conn.executemany("INSERT INTO chat_search(body, session, message_id) VALUES (?, ?, ?)",
                         [(fold(text), session, message_id) for message_id, session, text in rows])


CHAT_MIGRATIONS = [  # of data/chat.sqlite3, which the study projects share (project_store.py)
    (1, "chat_and_study_projects", (
        "CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, state TEXT NOT NULL)",
        """CREATE TABLE IF NOT EXISTS receipts (session TEXT, request TEXT, fingerprint TEXT,
            response TEXT, created_at REAL, PRIMARY KEY(session, request))""",
        _date_old_receipts,
        "CREATE INDEX IF NOT EXISTS receipts_created_idx ON receipts(created_at)",
        "CREATE TABLE IF NOT EXISTS attachments (id TEXT PRIMARY KEY, session TEXT, text TEXT, expires REAL)",
        """CREATE TABLE IF NOT EXISTS hust_attempts (portal TEXT, semester TEXT, code TEXT,
            status TEXT, PRIMARY KEY(portal, semester, code))""",
        """CREATE TABLE IF NOT EXISTS chat_messages (id INTEGER PRIMARY KEY AUTOINCREMENT,
            session TEXT NOT NULL, request TEXT NOT NULL, role TEXT NOT NULL,
            text TEXT NOT NULL, payload TEXT, UNIQUE(session, request, role))""",
        """CREATE TABLE IF NOT EXISTS chat_summaries (session TEXT PRIMARY KEY, upto_id INTEGER NOT NULL,
            summary TEXT NOT NULL, updated_at REAL)""",
        "CREATE TABLE IF NOT EXISTS chat_compactions (session TEXT PRIMARY KEY, stats TEXT NOT NULL)",
        "CREATE TABLE IF NOT EXISTS chat_labels (session TEXT PRIMARY KEY, title TEXT, pinned_at REAL)",
        """CREATE VIRTUAL TABLE IF NOT EXISTS chat_search USING fts5(body, session UNINDEXED,
            message_id UNINDEXED, tokenize='unicode61')""",
        _index_old_messages,
        """CREATE TABLE IF NOT EXISTS study_projects (id TEXT PRIMARY KEY, name TEXT NOT NULL,
            subject TEXT NOT NULL, level TEXT NOT NULL, student_goal TEXT NOT NULL, deadlines TEXT NOT NULL,
            custom_instructions TEXT NOT NULL, student_notes TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
        """CREATE TABLE IF NOT EXISTS study_documents (id TEXT PRIMARY KEY, project_id TEXT NOT NULL
            REFERENCES study_projects(id) ON DELETE CASCADE, filename TEXT NOT NULL, content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
        """CREATE TABLE IF NOT EXISTS study_sessions (session_id TEXT PRIMARY KEY, project_id TEXT NOT NULL
            REFERENCES study_projects(id) ON DELETE CASCADE)""",
        "CREATE INDEX IF NOT EXISTS study_documents_project_idx ON study_documents(project_id)",
        "CREATE INDEX IF NOT EXISTS study_sessions_project_idx ON study_sessions(project_id)",
    )),
]


@contextmanager
def connection():
    # DB_PATH is read through app.chat_store at call time, so tests can point it at a temporary file.
    with open_db(_legacy_store().DB_PATH, migrations=CHAT_MIGRATIONS) as conn:
        yield conn


def get_state(session):
    if dsn := _legacy_store().postgres_url():
        from app import chat_postgres
        return chat_postgres.get_state(dsn, session)
    with _legacy_store().connection() as conn:
        row = conn.execute("SELECT state FROM sessions WHERE id=?", (session,)).fetchone()
    return json.loads(row[0]) if row else {"pending": None, "history": [], "listed": []}


def put_state(session, state):
    if dsn := _legacy_store().postgres_url():
        from app import chat_postgres
        return chat_postgres.put_state(dsn, session, state)
    with _legacy_store().connection() as conn:
        conn.execute("INSERT OR REPLACE INTO sessions VALUES (?, ?)", (session, json.dumps(state, ensure_ascii=False)))


def receipt(session, request):
    if dsn := _legacy_store().postgres_url():
        from app import chat_postgres
        return chat_postgres.receipt(dsn, session, request)
    with _legacy_store().connection() as conn:
        return conn.execute("SELECT fingerprint, response FROM receipts WHERE session=? AND request=?", (session, request)).fetchone()


def claim_receipt(session, request, fingerprint):
    """Atomically claim a request without replacing an existing receipt."""
    _maybe_prune_receipts(session, request)
    if dsn := _legacy_store().postgres_url():
        from app import chat_postgres
        return chat_postgres.claim_receipt(dsn, session, request, fingerprint)
    with _legacy_store().connection() as conn:
        cursor = conn.execute(
            """INSERT OR IGNORE INTO receipts(session, request, fingerprint, response, created_at)
               VALUES (?, ?, ?, NULL, ?)""",
            (session, request, fingerprint, time.time()),
        )
        row = conn.execute(
            "SELECT fingerprint, response FROM receipts WHERE session=? AND request=?", (session, request)
        ).fetchone()
        return cursor.rowcount == 1, row


def release_unfinished_receipt(session, request, fingerprint):
    """Release a failed read-only request without changing a completed receipt."""
    if dsn := _legacy_store().postgres_url():
        from app import chat_postgres
        return chat_postgres.release_unfinished_receipt(dsn, session, request, fingerprint)
    with _legacy_store().connection() as conn:
        cursor = conn.execute(
            "DELETE FROM receipts WHERE session=? AND request=? AND fingerprint=? AND response IS NULL",
            (session, request, fingerprint),
        )
        return cursor.rowcount == 1


def put_receipt(session, request, fingerprint, response=None):
    if dsn := _legacy_store().postgres_url():
        from app import chat_postgres
        return chat_postgres.put_receipt(dsn, session, request, fingerprint, response)
    with _legacy_store().connection() as conn:
        # Named columns (the table gained created_at); a replaced receipt keeps the time it was first claimed.
        conn.execute("""INSERT OR REPLACE INTO receipts(session, request, fingerprint, response, created_at)
            VALUES (?, ?, ?, ?, COALESCE((SELECT created_at FROM receipts WHERE session=? AND request=?), ?))""",
            (session, request, fingerprint, json.dumps(response, ensure_ascii=False) if response else None,
             session, request, time.time()))


def prune_receipts(keep=None, now=None) -> int:
    """Delete receipts claimed more than 30 days ago, except ``keep`` (the (session, request) being claimed)."""
    cutoff = (time.time() if now is None else now) - RECEIPT_TTL_SECONDS
    keep_session, keep_request = keep or ("", "")
    if dsn := _legacy_store().postgres_url():
        from app import chat_postgres
        return chat_postgres.prune_receipts(dsn, cutoff, keep_session, keep_request)
    with _legacy_store().connection() as conn:
        return conn.execute("DELETE FROM receipts WHERE created_at < ? AND NOT (session=? AND request=?)",
                            (cutoff, keep_session, keep_request)).rowcount


def responses_since(since) -> list[str]:
    """The saved answers (JSON text) of the requests claimed at or after ``since`` (epoch seconds), every
    conversation: what the chat could still show. Used by the wayfinding image cleanup to keep the images they use."""
    if dsn := _legacy_store().postgres_url():
        from app import chat_postgres
        return chat_postgres.responses_since(dsn, since)
    with _legacy_store().connection() as conn:
        rows = conn.execute("SELECT response FROM receipts WHERE created_at >= ? AND response IS NOT NULL",
                            (float(since),)).fetchall()
    return [row[0] for row in rows]


def _maybe_prune_receipts(session, request) -> None:
    """Prune on a claim, at most once an hour per process; a failure never blocks the request."""
    global _last_receipt_prune
    now = time.time()
    with _prune_lock:
        if now - _last_receipt_prune < RECEIPT_PRUNE_EVERY_SECONDS:
            return
        _last_receipt_prune = now
    try:
        removed = prune_receipts(keep=(session, request), now=now)
        if removed:
            logger.info("pruned %s chat receipts older than 30 days", removed)
    except Exception:
        logger.warning("could not prune old chat receipts", exc_info=True)


def put_attachment(session, attachment, text):
    if dsn := _legacy_store().postgres_url():
        from app import chat_postgres
        return chat_postgres.put_attachment(dsn, session, attachment, text)
    with _legacy_store().connection() as conn:
        conn.execute("DELETE FROM attachments WHERE expires < ?", (time.time(),))
        conn.execute("INSERT INTO attachments VALUES (?, ?, ?, ?)", (attachment, session, text, time.time() + 3600))


def purge_attachments(now=None) -> int:
    """Delete the attachment text (OCR, text files) whose hour has passed; put_attachment does it too, but only when
    the next file comes, so the hourly cleanup (app/core/retention.py) calls this. Returns the rows deleted."""
    now = time.time() if now is None else float(now)
    if dsn := _legacy_store().postgres_url():
        from app import chat_postgres
        return chat_postgres.purge_attachments(dsn, now)
    with _legacy_store().connection() as conn:
        return conn.execute("DELETE FROM attachments WHERE expires < ?", (now,)).rowcount


def attachment_text(session, attachment):
    if dsn := _legacy_store().postgres_url():
        from app import chat_postgres
        return chat_postgres.attachment_text(dsn, session, attachment)
    with _legacy_store().connection() as conn:
        row = conn.execute("SELECT text FROM attachments WHERE id=? AND session=? AND expires>?", (attachment, session, time.time())).fetchone()
    return row[0] if row else None



HIDDEN_PAYLOAD = json.dumps({"hidden": True})


def record_exchange(session, request, question, response, hidden=False):
    """Archive full chat turns once per request; existing short-term state stays bounded.

    ``hidden``: the question was sent by the page (ChatRequest.resume), not typed; the history does not show it.
    """
    checked = guardrails.answer(response.get("answer") or "")  # what is kept is what the student may read
    if checked.changed:
        response = {**response, "answer": checked.text}
    if how := google_data.kind():  # kept from the models of models/google_rule.py in later turns
        response = {**response, google_data.PAYLOAD_KEY: how}
    if dsn := _legacy_store().postgres_url():
        from app import chat_postgres
        return chat_postgres.record_exchange(dsn, session, request, question, response, hidden=hidden)
    with _legacy_store().connection() as conn:
        for role, text, payload in (("user", question, HIDDEN_PAYLOAD if hidden else None),
                                    ("assistant", response["answer"], json.dumps(response, ensure_ascii=False))):
            added = conn.execute("""INSERT OR IGNORE INTO chat_messages(session, request, role, text, payload)
                VALUES (?, ?, ?, ?, ?)""", (session, request, role, text, payload))
            if added.rowcount:  # the session search index (docs/memory.md), folded so "thuong" finds "thượng"
                conn.execute("INSERT INTO chat_search(body, session, message_id) VALUES (?, ?, ?)",
                             (fold(text), session, added.lastrowid))


def transcript(session):
    if dsn := _legacy_store().postgres_url():
        from app import chat_postgres
        return chat_postgres.transcript(dsn, session)
    with _legacy_store().connection() as conn:
        rows = conn.execute("SELECT role, text, payload FROM chat_messages WHERE session=? ORDER BY id", (session,)).fetchall()
    return transcript_entries(rows)


def transcript_entries(rows):
    """(role, text, payload) rows as history entries; a hidden question is ``hidden: True`` instead of a payload."""
    entries = []
    for role, text, payload in rows:
        data = json.loads(payload) if payload else None
        if role == "user":
            entries.append({"role": role, "text": text, **({"hidden": True} if data and data.get("hidden") else {})})
        else:
            entries.append({"role": role, "text": text, **({"payload": data} if data else {})})
    return entries


def conversation_title(text: str) -> str:
    return " ".join(text.split())[:80] or "Cuộc trò chuyện"


def conversation_entry(session, text, title=None, pinned_at=None) -> dict:
    """One row of the conversation list: the student's own title, else the first question; ``pinned`` only when it is."""
    return {"id": session, "title": title or conversation_title(text), **({"pinned": True} if pinned_at else {})}


def label_conversation(session, title=None, pinned=None) -> bool:
    """Rename and/or pin a saved conversation; False when it has no messages. ``None`` leaves that part as it is, a
    blank ``title`` goes back to the first question."""
    if title is not None:
        title = " ".join(title.split())[:80]
    if dsn := _legacy_store().postgres_url():
        from app import chat_postgres
        return chat_postgres.label_conversation(dsn, session, title, pinned)
    with _legacy_store().connection() as conn:
        if conn.execute("SELECT 1 FROM chat_messages WHERE session=? LIMIT 1", (session,)).fetchone() is None:
            return False
        conn.execute("INSERT OR IGNORE INTO chat_labels(session) VALUES (?)", (session,))
        if title is not None:
            conn.execute("UPDATE chat_labels SET title=? WHERE session=?", (title or None, session))
        if pinned is not None:
            conn.execute("UPDATE chat_labels SET pinned_at=? WHERE session=?", (time.time() if pinned else None, session))
    return True


def conversations(limit=None, offset=0, project_id=None, standalone=False):
    """Saved conversations: the pinned ones (last pinned first), then the others, most recently active first.

    ``project_id``: only that project's chats; ``standalone``: only chats outside every project; neither: all.
    ``limit``/``offset`` page the list (``limit=None``: everything from ``offset``).
    """
    if dsn := _legacy_store().postgres_url():
        from app import chat_postgres
        return chat_postgres.conversations(dsn, limit=limit, offset=offset, project_id=project_id, standalone=standalone)
    with _legacy_store().connection() as conn:
        where, params = "", []
        # study_sessions lives in this file too, created by project_store; before any project it may not exist.
        has_projects = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='study_sessions'").fetchone() is not None
        if project_id is not None:
            if not has_projects:
                return []
            where = "WHERE first_message.session IN (SELECT session_id FROM study_sessions WHERE project_id=?)"
            params.append(project_id)
        elif standalone and has_projects:
            where = "WHERE first_message.session NOT IN (SELECT session_id FROM study_sessions)"
        rows = conn.execute(f"""SELECT first_message.session, first_message.text, label.title, label.pinned_at
            FROM chat_messages AS first_message
            JOIN (SELECT session, MIN(CASE WHEN role='user' THEN id END) AS first_id,
                         MAX(id) AS last_id FROM chat_messages GROUP BY session) AS summary
              ON first_message.id=summary.first_id
            LEFT JOIN chat_labels AS label ON label.session=first_message.session
            {where}
            ORDER BY label.pinned_at IS NULL, label.pinned_at DESC, summary.last_id DESC
            LIMIT ? OFFSET ?""", (*params, -1 if limit is None else int(limit), int(offset))).fetchall()
    return [conversation_entry(*row) for row in rows]


def delete_conversation(session) -> bool:
    """Delete one conversation: its messages, task state, request receipts and attachment text (OCR).

    Returns whether anything was stored for it. The project link (study_sessions) is project_store's to remove.
    """
    if dsn := _legacy_store().postgres_url():
        from app import chat_postgres
        return chat_postgres.delete_conversation(dsn, session)
    with _legacy_store().connection() as conn:
        removed = 0
        for statement in ("DELETE FROM chat_messages WHERE session=?", "DELETE FROM sessions WHERE id=?",
                          "DELETE FROM receipts WHERE session=?", "DELETE FROM attachments WHERE session=?"):
            removed += conn.execute(statement, (session,)).rowcount
        conn.execute("DELETE FROM chat_search WHERE session=?", (session,))
        conn.execute("DELETE FROM chat_summaries WHERE session=?", (session,))
        conn.execute("DELETE FROM chat_compactions WHERE session=?", (session,))
        conn.execute("DELETE FROM chat_labels WHERE session=?", (session,))
    return removed > 0


# --- Memory (docs/memory.md): SQLite only; with CHAT_DATABASE_URL set these find nothing -----------------------------

def messages_since(session, after_id=0):
    """[(id, role, text)] of one conversation after message ``after_id``, oldest first."""
    if _legacy_store().postgres_url():
        return []
    with _legacy_store().connection() as conn:
        return conn.execute("SELECT id, role, text FROM chat_messages WHERE session=? AND id>? ORDER BY id",
                            (session, int(after_id))).fetchall()


def google_messages(session) -> dict[int, str]:
    """{message id: "read" | "earlier"}: the conversation's answers that may hold Google Calendar data (google_data.py)."""
    if _legacy_store().postgres_url():
        return {}
    path = "$." + google_data.PAYLOAD_KEY
    with _legacy_store().connection() as conn:
        return dict(conn.execute("""SELECT id, json_extract(payload, ?) FROM chat_messages
            WHERE session=? AND role='assistant' AND payload LIKE ? AND json_extract(payload, ?) IS NOT NULL""",
                                 (path, session, f"%{google_data.PAYLOAD_KEY}%", path)).fetchall())


def summary(session):
    """(upto_id, text) of the conversation's summary of its older turns, or None."""
    if _legacy_store().postgres_url():
        return None
    with _legacy_store().connection() as conn:
        row = conn.execute("SELECT upto_id, summary FROM chat_summaries WHERE session=?", (session,)).fetchone()
    return (row[0], row[1]) if row else None


def put_summary(session, upto_id, text):
    if _legacy_store().postgres_url():
        return
    with _legacy_store().connection() as conn:
        conn.execute("""INSERT INTO chat_summaries(session, upto_id, summary, updated_at) VALUES (?, ?, ?, ?)
            ON CONFLICT(session) DO UPDATE SET upto_id=excluded.upto_id, summary=excluded.summary,
            updated_at=excluded.updated_at""", (session, int(upto_id), text, time.time()))


def compaction(session):
    """The conversation's last compaction (docs/memory.md §1): ``{folded, messages, tokens_before, tokens_after, at,
    count}``, ``folded`` = how many messages of ``transcript`` the summary covers; None before the first."""
    if _legacy_store().postgres_url():
        return None
    with _legacy_store().connection() as conn:
        row = conn.execute("SELECT stats FROM chat_compactions WHERE session=?", (session,)).fetchone()
        if not row:
            return None
        stats = json.loads(row[0])
        upto = conn.execute("SELECT upto_id FROM chat_summaries WHERE session=?", (session,)).fetchone()
        if upto:
            stats["folded"] = conn.execute("SELECT COUNT(*) FROM chat_messages WHERE session=? AND id<=?",
                                           (session, upto[0])).fetchone()[0]
    return stats


def put_compaction(session, stats):
    if _legacy_store().postgres_url():
        return
    with _legacy_store().connection() as conn:
        conn.execute("INSERT INTO chat_compactions(session, stats) VALUES (?, ?) ON CONFLICT(session) DO UPDATE SET "
                     "stats=excluded.stats", (session, json.dumps(stats, ensure_ascii=False)))


def messages_after(after_id: int = 0, limit: int = 400):
    """[(id, session, role, text)] of every conversation after message ``after_id`` (the dreaming pass's checkpoint,
    memory/dreaming.py), oldest first, at most ``limit`` (the newest of them). SQLite only."""
    if _legacy_store().postgres_url():
        return []
    with _legacy_store().connection() as conn:
        rows = conn.execute("SELECT id, session, role, text FROM chat_messages WHERE id>? ORDER BY id DESC LIMIT ?",
                            (int(after_id), int(limit))).fetchall()
    return rows[::-1]


def search_messages(query, session=None, limit=20):
    """Messages matching every word of ``query`` (diacritics ignored), best first: [{id, session, role, text, title}].
    ``session``: only that conversation. SQLite FTS5 only."""
    words = [word for word in re.findall(r"\w+", fold(query or "")) if len(word) > 1][:12]
    if _legacy_store().postgres_url() or not words:
        return []
    match = " ".join('"' + word + '"' for word in words)
    where, params = "chat_search MATCH ?", [match]
    if session:
        where += " AND chat_search.session=?"
        params.append(session)
    with _legacy_store().connection() as conn:
        rows = conn.execute(f"""SELECT m.id, m.session, m.role, m.text FROM chat_search
            JOIN chat_messages AS m ON m.id = chat_search.message_id
            WHERE {where} ORDER BY bm25(chat_search) LIMIT ?""", (*params, int(limit))).fetchall()
        firsts = {}
        for _, found_session, _, _ in rows:
            if found_session not in firsts:
                first = conn.execute("SELECT text FROM chat_messages WHERE session=? AND role='user' ORDER BY id LIMIT 1",
                                     (found_session,)).fetchone()
                label = conn.execute("SELECT title FROM chat_labels WHERE session=?", (found_session,)).fetchone()
                firsts[found_session] = ((label[0] if label else None)
                                         or (conversation_title(first[0]) if first else "Cuộc trò chuyện"))
    return [{"id": message_id, "session": found_session, "role": role, "text": text, "title": firsts[found_session]}
            for message_id, found_session, role, text in rows]
