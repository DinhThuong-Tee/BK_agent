"""F126: deleting a conversation, the 30-day receipt TTL, and paging the conversation list (SQLite and PostgreSQL)."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import chat_postgres, chat_store
from app.core import sqlite_db
from app.core.session_guard import session_guard
from app.db.repositories import chat_store as repository
from app.db.repositories import project_store
from app.db.runner import MIGRATION_DIR
from app.main import app

DAY = 24 * 3600
PAYLOAD = {"answer": "Đã trả lời"}


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def no_prune(monkeypatch):
    """Claims in these tests must not prune unless the test asks for it."""
    monkeypatch.setattr(repository, "_last_receipt_prune", float("inf"))


def stored(session):
    with chat_store.connection() as conn:
        return {table: conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {column}=?", (session,)).fetchone()[0]
                for table, column in (("chat_messages", "session"), ("sessions", "id"),
                                      ("receipts", "session"), ("attachments", "session"))}


def fill(session, question="Câu hỏi"):
    request = str(uuid4())
    chat_store.put_state(session, {"pending": None, "history": []})
    chat_store.claim_receipt(session, request, "fp")
    chat_store.put_receipt(session, request, "fp", PAYLOAD)
    chat_store.put_attachment(session, str(uuid4()), "Nội dung OCR giấy tờ")
    chat_store.record_exchange(session, request, question, PAYLOAD)


def create_project(client, name="Giải tích 1"):
    response = client.post("/v1/projects", json={"name": name, "subject": "Toán", "level": "Năm 1"})
    assert response.status_code == 201, response.text
    return response.json()["id"]


# --- delete -------------------------------------------------------------------------------------------------------

def test_delete_removes_messages_state_receipts_and_attachments(client, no_prune):
    gone, kept = str(uuid4()), str(uuid4())
    fill(gone)
    fill(kept)
    assert all(stored(gone).values())
    response = client.delete(f"/v1/chat/sessions/{gone}")
    assert response.status_code == 200, response.text
    assert response.json() == {"deleted": True, "session_id": gone}
    assert stored(gone) == {"chat_messages": 0, "sessions": 0, "receipts": 0, "attachments": 0}
    assert all(stored(kept).values())
    assert [item["id"] for item in client.get("/v1/chat/sessions").json()["sessions"]] == [kept]
    assert client.delete(f"/v1/chat/sessions/{gone}").status_code == 404  # nothing left to delete


def test_delete_is_refused_from_another_site(client, no_prune):
    session = str(uuid4())
    fill(session)
    response = client.delete(f"/v1/chat/sessions/{session}", headers={"Origin": "http://evil.example"})
    assert response.status_code == 403
    response = client.delete(f"/v1/chat/sessions/{session}", headers={"Sec-Fetch-Site": "cross-site"})
    assert response.status_code == 403
    assert stored(session)["chat_messages"] == 2


def test_delete_waits_for_a_running_request(client, no_prune):
    session = str(uuid4())
    fill(session)
    with session_guard(session) as acquired:
        assert acquired
        assert client.delete(f"/v1/chat/sessions/{session}").status_code == 409
    assert stored(session)["chat_messages"] == 2


def test_deleting_a_project_chat_keeps_the_project_and_its_documents(client, no_prune):
    project = create_project(client)
    upload = client.post(f"/v1/projects/{project}/documents", content="Tích phân Riemann".encode(),
                         headers={"X-Filename": "slide.md", "Content-Type": "text/plain"})
    assert upload.status_code == 201, upload.text
    session = str(uuid4())
    project_store.bind_session(project, session)
    fill(session)
    # The chat belongs to the project: deleting it from outside the project (or another project) is a 404.
    assert client.delete(f"/v1/chat/sessions/{session}").status_code == 404
    assert client.delete(f"/v1/chat/sessions/{session}?project_id={uuid4()}").status_code == 404
    response = client.delete(f"/v1/chat/sessions/{session}?project_id={project}")
    assert response.status_code == 200, response.text
    assert stored(session)["chat_messages"] == 0
    assert project_store.project_for_session(session) is None
    assert client.get(f"/v1/projects/{project}").status_code == 200
    assert [doc["filename"] for doc in client.get(f"/v1/projects/{project}/documents").json()["documents"]] == ["slide.md"]


def test_invalid_session_id_is_rejected(client):
    assert client.delete("/v1/chat/sessions/not-a-uuid").status_code == 422


# --- receipt TTL ---------------------------------------------------------------------------------------------------

def receipt_rows():
    with chat_store.connection() as conn:
        return {(s, r): (f, resp, created) for s, r, f, resp, created in
                conn.execute("SELECT session, request, fingerprint, response, created_at FROM receipts")}


def age(session, request, days):
    with chat_store.connection() as conn:
        conn.execute("UPDATE receipts SET created_at=? WHERE session=? AND request=?",
                     (chat_store.time.time() - days * DAY, session, request))


def test_receipt_records_claim_time_and_keeps_it_when_answered(no_prune):
    before = chat_store.time.time()
    chat_store.claim_receipt("s", "r", "fp")
    claimed = receipt_rows()[("s", "r")][2]
    assert claimed >= before
    age("s", "r", 2)
    chat_store.put_receipt("s", "r", "fp", PAYLOAD)
    fingerprint, response, created = receipt_rows()[("s", "r")]
    assert (fingerprint, response) == ("fp", '{"answer": "Đã trả lời"}')
    assert created < before  # still the claim time, not the time of the answer
    chat_store.put_receipt("s", "fresh", "fp", PAYLOAD)  # a receipt written without a claim gets "now"
    assert receipt_rows()[("s", "fresh")][2] >= before


def test_old_receipts_are_pruned_on_a_claim_at_most_once_an_hour(monkeypatch):
    monkeypatch.setattr(repository, "_last_receipt_prune", float("inf"))
    for request in ("old", "recent", "running"):
        chat_store.claim_receipt("s", request, "fp")
    chat_store.put_receipt("s", "old", "fp", PAYLOAD)
    age("s", "old", 31)
    age("s", "recent", 29)
    age("s", "running", 40)  # the request being resent below: still in use, so it is kept

    monkeypatch.setattr(repository, "_last_receipt_prune", 0.0)
    claimed, previous = chat_store.claim_receipt("s", "running", "fp")
    assert (claimed, previous) == (False, ("fp", None))  # replay protection held: the request does not run again
    assert set(receipt_rows()) == {("s", "recent"), ("s", "running")}

    chat_store.claim_receipt("s", "another", "fp")
    age("s", "recent", 31)
    chat_store.claim_receipt("s", "third", "fp")  # within the hour: no second prune
    assert ("s", "recent") in receipt_rows()


def test_a_failed_prune_does_not_block_the_claim(monkeypatch):
    monkeypatch.setattr(repository, "_last_receipt_prune", 0.0)
    with patch.object(repository, "prune_receipts", side_effect=sqlite3.OperationalError("locked")):
        assert chat_store.claim_receipt("s", "r", "fp")[0] is True


def test_existing_sqlite_database_gains_created_at(tmp_path, monkeypatch, no_prune):
    path = tmp_path / "old.sqlite3"
    with sqlite3.connect(path) as conn:
        conn.execute("""CREATE TABLE receipts (session TEXT, request TEXT, fingerprint TEXT,
            response TEXT, PRIMARY KEY(session, request))""")
        conn.execute("INSERT INTO receipts VALUES ('s', 'r', 'fp', NULL)")
    monkeypatch.setattr(chat_store, "DB_PATH", path)
    rows = receipt_rows()
    assert rows[("s", "r")][2] is not None  # the upgrade time: kept another 30 days
    chat_store.put_receipt("s", "r2", "fp", PAYLOAD)  # named columns work on the upgraded table
    assert set(receipt_rows()) == {("s", "r"), ("s", "r2")}
    sqlite_db.ready.discard(str(path))
    assert receipt_rows()[("s", "r")] == rows[("s", "r")]  # a second upgrade check changes nothing


def test_receipt_migration_is_additive():
    sql = (MIGRATION_DIR / "0004_receipt_created_at.sql").read_text(encoding="utf-8")
    assert "ALTER TABLE chat_receipts ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now()" in sql
    assert "CREATE INDEX IF NOT EXISTS" in sql
    assert "DROP" not in sql.upper()


# --- paging --------------------------------------------------------------------------------------------------------

def test_conversation_list_pages(client):
    sessions = [str(uuid4()) for _ in range(5)]
    for index, session in enumerate(sessions):
        chat_store.record_exchange(session, str(uuid4()), f"Câu {index}", PAYLOAD)
    newest_first = sessions[::-1]
    everything = client.get("/v1/chat/sessions").json()
    assert [item["id"] for item in everything["sessions"]] == newest_first
    assert (everything["has_more"], everything["next_offset"]) == (False, None)
    first = client.get("/v1/chat/sessions?limit=2").json()
    assert [item["id"] for item in first["sessions"]] == newest_first[:2]
    assert (first["has_more"], first["next_offset"]) == (True, 2)
    middle = client.get("/v1/chat/sessions?limit=2&offset=2").json()
    assert [item["id"] for item in middle["sessions"]] == newest_first[2:4]
    last = client.get("/v1/chat/sessions?limit=2&offset=4").json()
    assert [item["id"] for item in last["sessions"]] == newest_first[4:]
    assert (last["has_more"], last["next_offset"]) == (False, None)
    assert client.get("/v1/chat/sessions?limit=0").status_code == 422
    assert client.get("/v1/chat/sessions?limit=201").status_code == 422
    assert client.get("/v1/chat/sessions?offset=-1").status_code == 422


def test_default_page_is_fifty(client):
    with chat_store.connection() as conn:
        conn.executemany("INSERT INTO chat_messages(session, request, role, text) VALUES (?, 'r', 'user', 'Hỏi')",
                         [(str(uuid4()),) for _ in range(51)])
    body = client.get("/v1/chat/sessions").json()
    assert (len(body["sessions"]), body["has_more"], body["next_offset"]) == (50, True, 50)


def test_paging_respects_the_project_filter(client):
    project = create_project(client)
    inside = [str(uuid4()) for _ in range(3)]
    outside = [str(uuid4()) for _ in range(3)]
    for session in inside:
        project_store.bind_session(project, session)
    for session in [*inside, *outside]:
        chat_store.record_exchange(session, str(uuid4()), "Hỏi", PAYLOAD)
    page = client.get(f"/v1/chat/sessions?project_id={project}&limit=2").json()
    assert [item["id"] for item in page["sessions"]] == inside[::-1][:2] and page["has_more"]
    rest = client.get(f"/v1/chat/sessions?project_id={project}&limit=2&offset=2").json()
    assert [item["id"] for item in rest["sessions"]] == inside[:1] and not rest["has_more"]
    plain = client.get("/v1/chat/sessions?limit=10").json()
    assert [item["id"] for item in plain["sessions"]] == outside[::-1]


def test_list_without_any_project_table(client, tmp_path, monkeypatch):
    monkeypatch.setattr(chat_store, "DB_PATH", tmp_path / "fresh.sqlite3")
    session = str(uuid4())
    chat_store.record_exchange(session, "r", "Hỏi", PAYLOAD)
    assert [item["id"] for item in chat_store.conversations(standalone=True)] == [session]
    assert chat_store.conversations(project_id=str(uuid4())) == []


def test_rename_and_pin_a_conversation(client):
    first, second = str(uuid4()), str(uuid4())
    for session in (first, second):
        chat_store.record_exchange(session, str(uuid4()), "Câu hỏi đầu", PAYLOAD)
    url = f"/v1/chat/sessions/{first}"
    listed = lambda: client.get("/v1/chat/sessions").json()["sessions"]
    assert client.patch(url, json={"title": "  Học   bổng kỳ 1 "}).status_code == 200
    assert listed() == [{"id": second, "title": "Câu hỏi đầu"}, {"id": first, "title": "Học bổng kỳ 1"}]
    assert client.patch(url, json={"pinned": True}).status_code == 200  # the title stays
    assert listed()[0] == {"id": first, "title": "Học bổng kỳ 1", "pinned": True}
    assert client.patch(url, json={"pinned": False, "title": ""}).status_code == 200
    assert listed() == [{"id": second, "title": "Câu hỏi đầu"}, {"id": first, "title": "Câu hỏi đầu"}]


def test_label_is_refused_for_unknown_chats_and_other_sites_and_goes_with_the_chat(client):
    session = str(uuid4())
    url = f"/v1/chat/sessions/{session}"
    assert client.patch(url, json={"pinned": True}).status_code == 404
    chat_store.record_exchange(session, "r", "Hỏi", PAYLOAD)
    assert client.patch(url, json={"pinned": True}, headers={"origin": "https://evil.example"}).status_code == 403
    assert client.patch(url, json={"title": "x" * 201}).status_code == 422
    assert client.patch(f"{url}?project_id={uuid4()}", json={"pinned": True}).status_code == 404
    assert client.patch(url, json={"title": "Tên cũ", "pinned": True}).status_code == 200
    assert client.delete(url).status_code == 200
    chat_store.record_exchange(session, "r2", "Hỏi lại", PAYLOAD)
    assert chat_store.conversations() == [{"id": session, "title": "Hỏi lại"}]


# --- PostgreSQL (fakes) --------------------------------------------------------------------------------------------

class FakeConnection:
    def __init__(self, rows=()):
        self.statements = []
        self.rows = list(rows)

    def execute(self, statement, params=None):
        self.statements.append((" ".join(statement.split()), params))
        return SimpleNamespace(rowcount=1, fetchall=lambda: self.rows, fetchone=lambda: None)


@pytest.fixture
def fake_postgres(monkeypatch):
    conn = FakeConnection()

    @contextmanager
    def connection(dsn):
        assert dsn == "fake-dsn"
        yield conn

    monkeypatch.setattr(chat_postgres, "connection", connection)
    return conn


def test_postgres_prune_keeps_the_claimed_receipt(fake_postgres):
    assert chat_postgres.prune_receipts("fake-dsn", 1000.0, "s", "r") == 1
    statement, params = fake_postgres.statements[0]
    assert "DELETE FROM chat_receipts WHERE created_at < to_timestamp(%s)" in statement
    assert "NOT (session=%s AND request=%s)" in statement
    assert params == (1000.0, "s", "r")


def test_postgres_delete_conversation_clears_every_table(fake_postgres):
    assert chat_postgres.delete_conversation("fake-dsn", "s") is True
    tables = [statement.split()[2] for statement, _ in fake_postgres.statements]
    assert tables == ["chat_messages", "chat_sessions", "chat_receipts", "chat_attachments", "chat_labels"]
    assert all(params == ("s",) for _, params in fake_postgres.statements)


def test_postgres_conversations_page_and_filter(fake_postgres):
    fake_postgres.rows = [("s1", "Kế hoạch\nhọc", None, None)]
    assert chat_postgres.conversations("fake-dsn", limit=3, offset=6, project_id="p") == [
        {"id": "s1", "title": "Kế hoạch học"}]
    statement, params = fake_postgres.statements[0]
    assert "session IN (SELECT session_id FROM study_sessions WHERE project_id=%s)" in statement
    assert statement.endswith("LIMIT %s OFFSET %s") and params == ("p", 3, 6)
    chat_postgres.conversations("fake-dsn", standalone=True)
    statement, params = fake_postgres.statements[1]
    assert "NOT IN (SELECT session_id FROM study_sessions)" in statement and params == (None, 0)


def test_chat_store_delegates_to_postgres(monkeypatch):
    monkeypatch.setattr(repository, "_last_receipt_prune", 0.0)
    with patch.object(chat_store, "postgres_url", return_value="fake-dsn"), \
         patch.object(chat_postgres, "delete_conversation", return_value=True) as delete, \
         patch.object(chat_postgres, "prune_receipts", return_value=0) as prune, \
         patch.object(chat_postgres, "claim_receipt", return_value=(True, ("fp", None))) as claim, \
         patch.object(chat_postgres, "conversations", return_value=[]) as listing:
        assert chat_store.delete_conversation("s") is True
        assert chat_store.claim_receipt("s", "r", "fp") == (True, ("fp", None))
        chat_store.conversations(limit=5, offset=10, standalone=True)
    delete.assert_called_once_with("fake-dsn", "s")
    (dsn, cutoff, keep_session, keep_request), _ = prune.call_args
    assert (dsn, keep_session, keep_request) == ("fake-dsn", "s", "r")
    assert abs(cutoff - (chat_store.time.time() - 30 * DAY)) < 60
    claim.assert_called_once_with("fake-dsn", "s", "r", "fp")
    listing.assert_called_once_with("fake-dsn", limit=5, offset=10, project_id=None, standalone=True)
    assert not Path(chat_store.DB_PATH).exists()
