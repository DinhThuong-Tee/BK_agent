import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app import chat_store
from app.main import app


class ChatStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        db_patch = patch.object(chat_store, "DB_PATH", Path(self.temp.name) / "chat.sqlite3")
        db_patch.start()
        self.addCleanup(db_patch.stop)
        env_patch = patch.dict("os.environ", {"CHAT_DATABASE_URL": ""})
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def test_full_transcript_is_idempotent_and_retrievable(self):
        session, request = str(uuid4()), str(uuid4())
        payload = {"answer": "Lịch học đã sẵn sàng", "citations": [], "actions": []}
        chat_store.record_exchange(session, request, "Lập lịch học", payload)
        chat_store.record_exchange(session, request, "Lập lịch học", payload)
        response = TestClient(app).get(f"/v1/chat/sessions/{session}/messages")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["messages"], [
            {"role": "user", "text": "Lập lịch học"},
            {"role": "assistant", "text": "Lịch học đã sẵn sàng", "payload": payload},
        ])
        self.assertIsNone(response.json()["pending"])

    def test_history_names_the_draft_still_waiting(self):
        session = str(uuid4())
        chat_store.put_state(session, {"pending": {"id": "d-1", "expires_at": "2026-11-18T10:15:00+07:00",
                                                   "intent": {"action": "calendar_add"}}, "history": []})
        body = TestClient(app).get(f"/v1/chat/sessions/{session}/messages").json()
        self.assertEqual(body["pending"], {"draft_id": "d-1", "expires_at": "2026-11-18T10:15:00+07:00"})

    def test_postgres_configuration_delegates_without_sqlite_write(self):
        with patch.dict("os.environ", {"CHAT_DATABASE_URL": "postgresql://bk:pass@localhost/bk"}), \
             patch("app.chat_postgres.put_state") as put_state, \
             patch("app.chat_postgres.conversations", return_value=[{"id": "session-1", "title": "Hỏi cũ"}]) as listing:
            chat_store.put_state("session-1", {"history": []})
            self.assertEqual(chat_store.conversations(), [{"id": "session-1", "title": "Hỏi cũ"}])
        put_state.assert_called_once_with("postgresql://bk:pass@localhost/bk", "session-1", {"history": []})
        listing.assert_called_once_with("postgresql://bk:pass@localhost/bk", limit=None, offset=0,
                                        project_id=None, standalone=False)
        self.assertFalse(chat_store.DB_PATH.exists())

    def test_conversation_list_uses_first_question_and_latest_activity(self):
        first, second = str(uuid4()), str(uuid4())
        payload = {"answer": "Đã trả lời"}
        chat_store.record_exchange(first, str(uuid4()), "Kế hoạch học\nGiải tích", payload)
        chat_store.record_exchange(second, str(uuid4()), "Lịch cá nhân", payload)
        chat_store.record_exchange(first, str(uuid4()), "Câu hỏi tiếp theo", payload)
        response = TestClient(app).get("/v1/chat/sessions")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["sessions"], [
            {"id": first, "title": "Kế hoạch học Giải tích"},
            {"id": second, "title": "Lịch cá nhân"},
        ])

    def test_invalid_session_id_is_rejected(self):
        self.assertEqual(TestClient(app).get("/v1/chat/sessions/not-a-uuid/messages").status_code, 422)


if __name__ == "__main__":
    unittest.main()
