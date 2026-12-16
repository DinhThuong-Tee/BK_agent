"""Google integration tests with isolated files and mocked network calls."""
import json
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlparse

from fastapi import FastAPI
from fastapi.testclient import TestClient
from requests import HTTPError
from fastapi import HTTPException

from app.skill_runtime.connections import google_calendar as google


class GoogleCalendarTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.patches = [patch.object(google, "CLIENT_FILE", root / "client.json"),
                        patch.object(google, "TOKEN_FILE", root / "token.bin")]
        for item in self.patches:
            item.start()
        google.pending.clear()
        google.destinations.clear()
        self.config = {"web": {"client_id": "test-client.apps.googleusercontent.com", "client_secret": "test-secret"}}
        app = FastAPI()
        app.include_router(google.router)
        self.client = TestClient(app, base_url="http://127.0.0.1:8000")  # the fixed OAuth host
        self.event = {"id": "67c18132-b146-4779-a126-e180bbaab1cd", "title": "Viết báo cáo", "day": "2026-11-03", "start": "13:00:00", "end": "15:00:00", "room": "Ở nhà", "reminder_minutes": 30, "category": "work", "status": "tentative"}

    def tearDown(self):
        self.client.close()
        google.pending.clear()
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def configure(self):
        google.CLIENT_FILE.write_text(json.dumps(self.config), encoding="utf-8")

    def test_missing_configuration_is_actionable(self):
        response = self.client.post("/v1/google/connect", json={})
        self.assertEqual(response.status_code, 503)
        self.assertIn("google-calendar-client.json", response.json()["detail"])

    def test_status_never_exposes_secrets(self):
        self.configure()
        google.local_secrets.save(google.TOKEN_FILE, {"token": "private-token", "refresh_token": "private-refresh"})
        response = self.client.get("/v1/google/status")
        self.assertNotIn("private-refresh", response.text)
        self.assertEqual(response.json()["connected"], True)
        self.assertNotIn("test-secret", response.text)
        self.assertNotIn("private-token", response.text)

    def test_authorization_has_pkce_state_and_fixed_callback(self):
        self.configure()
        response = self.client.post("/v1/google/connect", json={})
        self.assertEqual(response.status_code, 200)
        url = urlparse(response.json()["url"])
        query = parse_qs(url.query)
        self.assertEqual(url.hostname, "accounts.google.com")
        self.assertEqual(query["redirect_uri"], [google.REDIRECT_URI])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(query["access_type"], ["offline"])
        self.assertEqual(query["scope"], google.SCOPES)
        # Gmail shares the OAuth client: asking for its granted scopes too made oauthlib reject every token.
        self.assertNotIn("include_granted_scopes", query)
        state = query["state"][0]
        self.assertIn(state, google.pending)
        self.assertGreaterEqual(len(google.pending[state][1]), 43)
        self.assertIn("HttpOnly", response.headers["set-cookie"])
        self.assertIn("SameSite=lax", response.headers["set-cookie"])

    def test_external_origin_cannot_start_or_drop_oauth(self):
        for path, body in [("connect", {}), ("disconnect", {})]:
            response = self.client.post(f"/v1/google/{path}", json=body, headers={"Origin": "https://untrusted.example"})
            self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.post("/v1/google/connect", data={"a": "b"}).status_code, 415)

    def test_callback_needs_browser_cookie(self):
        google.pending["good-state"] = (time.monotonic() + 600, "verifier")
        response = self.client.get("/v1/google/callback?state=good-state&code=private-code")
        self.assertEqual(response.status_code, 400)
        self.assertIn("good-state", google.pending)
        self.assertNotIn("private-code", response.text)

    def test_denied_callback_consumes_state(self):
        google.pending["good-state"] = (time.monotonic() + 600, "verifier")
        self.client.cookies.set("google_oauth_state", "good-state")
        response = self.client.get("/v1/google/callback?state=good-state&error=access_denied", follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/?google=denied")
        self.assertNotIn("good-state", google.pending)
        self.assertFalse(google.TOKEN_FILE.exists())

    def test_expired_state_cannot_exchange_token(self):
        google.pending["old"] = (time.monotonic() - 1, "verifier")
        self.client.cookies.set("google_oauth_state", "old")
        with patch.object(google, "new_flow") as flow:
            response = self.client.get("/v1/google/callback?state=old&code=code")
            flow.assert_not_called()
        self.assertEqual(response.status_code, 400)

    def test_callback_exchanges_code_once_with_original_verifier(self):
        google.pending["good"] = (time.monotonic() + 600, "original-verifier")
        self.client.cookies.set("google_oauth_state", "good")
        flow = Mock()
        flow.credentials.has_scopes.return_value = True
        with patch.object(google, "new_flow", return_value=flow) as factory, patch.object(google, "save_credentials") as save:
            response = self.client.get("/v1/google/callback?state=good&code=one-time-code", follow_redirects=False)
            factory.assert_called_once_with(state="good", code_verifier="original-verifier")
            flow.fetch_token.assert_called_once_with(code="one-time-code", timeout=20)
            save.assert_called_once_with(flow.credentials)
            self.assertEqual(response.headers["location"], "/?google=connected")
        self.assertNotIn("good", google.pending)

    def test_event_body_preserves_planned_work_and_reminders(self):
        body = google.event_body(self.event)
        self.assertEqual(body["status"], "tentative")
        self.assertEqual(body["summary"], "Viết báo cáo")
        self.assertEqual(body["start"]["dateTime"], "2026-11-03T13:00:00+07:00")
        self.assertEqual(body["reminders"]["overrides"], [{"method": "popup", "minutes": 30}])
        self.assertNotIn("attendees", body)

    def test_insert_and_repeated_sync_use_same_google_id(self):
        session = Mock()
        session.get.return_value.status_code = 404
        session.post.return_value.status_code = 200
        self.assertEqual(google.publish_event(session, self.event), "created")
        created = session.post.call_args.kwargs["json"]
        session.get.return_value.status_code = 200
        session.get.return_value.json.return_value = {"id": created["id"], "etag": '"version1"', **google.event_body(self.event)}
        self.assertEqual(google.publish_event(session, self.event), "updated")
        self.assertTrue(session.patch.call_args.args[0].endswith(created["id"]))
        self.assertEqual(session.post.call_count, 1)
        self.assertEqual(session.patch.call_args.kwargs["headers"], {"If-Match": '"version1"'})

    def test_unowned_and_cancelled_events_not_overwritten(self):
        for remote in [{}, {"status": "cancelled", **{"extendedProperties": google.event_body(self.event)["extendedProperties"]}}]:
            session = Mock()
            session.get.return_value.status_code = 200
            session.get.return_value.json.return_value = remote
            with self.assertRaises(ValueError):
                google.publish_event(session, self.event)
            session.patch.assert_not_called()

    def test_race_on_insert_recovers_without_duplicate(self):
        session = Mock()
        not_found, existing = Mock(), Mock()
        not_found.status_code = 404
        existing.status_code = 200
        existing.json.return_value = google.event_body(self.event)
        session.get.side_effect = [not_found, existing]
        session.post.return_value.status_code = 409
        self.assertEqual(google.publish_event(session, self.event), "updated")
        self.assertEqual(session.post.call_count, 1)

    def test_legacy_sync_route_is_gone(self):
        self.assertEqual(self.client.post("/v1/google/sync", json={"event_ids": ["x"]}).status_code, 404)

    def test_disconnect_removes_local_token_without_calendar_mutation(self):
        google.TOKEN_FILE.write_bytes(b"placeholder")
        response = self.client.post("/v1/google/disconnect", json={})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(google.TOKEN_FILE.exists())

    def test_callback_returns_to_chat_when_requested(self):
        self.configure()
        response = self.client.post("/v1/google/connect", json={"return_to": "/"})
        state = parse_qs(urlparse(response.json()["url"]).query)["state"][0]
        flow = Mock(); flow.credentials.has_scopes.return_value = True
        with patch.object(google, "new_flow", return_value=flow), patch.object(google, "save_credentials"):
            response = self.client.get(f"/v1/google/callback?state={state}&code=test-code", follow_redirects=False)
        self.assertEqual(response.headers["location"], "/?google=connected")

    def test_calendar_read_follows_pagination(self):
        first, second = Mock(status_code=200), Mock(status_code=200)
        first.json.return_value = {"items": [{"id": "one", "summary": "Học"}], "nextPageToken": "page-two"}
        second.json.return_value = {"items": [{"id": "two", "summary": "Làm thêm"}]}
        with patch.object(google, "credentials", return_value=Mock()), patch.object(google, "save_credentials"), patch("google.auth.transport.requests.AuthorizedSession") as factory:
            session = factory.return_value.__enter__.return_value
            session.get.side_effect = [first, second]
            result = google.read_calendar(datetime.fromisoformat("2026-10-22T00:00:00+07:00"), datetime.fromisoformat("2026-10-29T00:00:00+07:00"))
            self.assertEqual(session.get.call_count, 2)
            self.assertEqual(session.get.call_args.kwargs["params"]["pageToken"], "page-two")
        self.assertEqual([item["id"] for item in result], ["one", "two"])

    def test_changed_remote_event_is_not_deleted_locally(self):
        response = Mock(); response.status_code = 412; response.raise_for_status.side_effect = HTTPError("changed")
        with patch.object(google, "credentials", return_value=Mock()), patch.object(google, "save_credentials"), patch("google.auth.transport.requests.AuthorizedSession") as factory:
            session = factory.return_value.__enter__.return_value
            session.delete.return_value = response
            result = google.remove_calendar_events([{"id": "remote", "title": "Lịch học", "etag": "v1", "local_id": "local"}])
        self.assertEqual(result[0]["status"], "changed")  # 412: never retried with the same snapshot (F055)

    def test_cancelled_class_cleanup_requires_google_ownership_marker(self):
        response = Mock(); response.status_code = 200; response.json.return_value = {"id": "other"}
        with patch.object(google, "credentials", return_value=Mock()), patch("google.auth.transport.requests.AuthorizedSession") as factory:
            session = factory.return_value.__enter__.return_value
            session.get.return_value = response
            with self.assertRaises(HTTPException) as caught:
                google.resolve_private_events([self.event])
            session.delete.assert_not_called()
        self.assertEqual(caught.exception.status_code, 409)

    def test_the_lock_is_free_while_google_answers(self):
        """L4: only the token file is locked; a slow calendar call does not block other calendar requests."""
        import threading
        free_during_call = []

        def slow_get(*args, **kwargs):
            other = threading.Thread(target=lambda: free_during_call.append(google.lock.acquire(timeout=1) and
                                                                            (google.lock.release() or True)))
            other.start()
            other.join()
            response = Mock(status_code=200)
            response.json.return_value = {"items": []}
            return response
        self.google_token_saved = []
        google.TOKEN_FILE.write_bytes(b"token")
        with patch.object(google, "credentials", return_value=Mock()), \
             patch.object(google, "save_credentials", side_effect=self.google_token_saved.append), \
             patch("google.auth.transport.requests.AuthorizedSession") as factory:
            factory.return_value.__enter__.return_value.get.side_effect = slow_get
            google.read_calendar(datetime.fromisoformat("2026-10-22T00:00:00+07:00"),
                                 datetime.fromisoformat("2026-10-23T00:00:00+07:00"))
        self.assertEqual(free_during_call, [True])
        self.assertEqual(len(self.google_token_saved), 1)  # the refreshed token is still saved afterwards

    def test_a_disconnect_during_the_call_is_not_undone(self):
        def disconnect_meanwhile(*args, **kwargs):
            google.TOKEN_FILE.unlink()
            response = Mock(status_code=200)
            response.json.return_value = {"items": []}
            return response
        google.TOKEN_FILE.write_bytes(b"token")
        with patch.object(google, "credentials", return_value=Mock()), patch.object(google, "save_credentials") as save, \
             patch("google.auth.transport.requests.AuthorizedSession") as factory:
            factory.return_value.__enter__.return_value.get.side_effect = disconnect_meanwhile
            google.read_calendar(datetime.fromisoformat("2026-10-22T00:00:00+07:00"),
                                 datetime.fromisoformat("2026-10-23T00:00:00+07:00"))
        save.assert_not_called()
        self.assertFalse(google.TOKEN_FILE.exists())

if __name__ == "__main__":
    unittest.main()


class GoogleExpiredSessionTests(unittest.TestCase):
    """The connections page keeps an expired Google session under «Của bạn» with «Kết nối lại»."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.patches = [patch.object(google, "CLIENT_FILE", root / "client.json"),
                        patch.object(google, "TOKEN_FILE", root / "token.bin")]
        for item in self.patches:
            item.start()
        google.CLIENT_FILE.write_text(json.dumps({"web": {"client_id": "test-client.apps.googleusercontent.com",
                                                          "client_secret": "test-secret"}}), encoding="utf-8")
        google.local_secrets.save(google.TOKEN_FILE, {"token": "old", "refresh_token": "dead", "client_id": "c",
                                                      "client_secret": "s", "expiry": "2020-01-01T00:00:00Z"})
        app = FastAPI()
        app.include_router(google.router)
        self.client = TestClient(app, base_url="http://127.0.0.1:8000")

    def tearDown(self):
        self.client.close()
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def refresh_fails(self, error):
        return patch("google.oauth2.credentials.Credentials.refresh", side_effect=error)

    def test_a_dead_grant_shows_expired_until_disconnect(self):
        from google.auth.exceptions import RefreshError
        self.assertEqual(self.client.get("/v1/google/status").json()["expired"], False)
        with self.refresh_fails(RefreshError("invalid_grant: Token has been expired or revoked.")):
            status = self.client.get("/v1/google/status?check=true").json()
        self.assertEqual((status["connected"], status["expired"]), (False, True))
        self.assertFalse(google.TOKEN_FILE.exists())
        self.client.post("/v1/google/disconnect", json={})
        self.assertEqual(self.client.get("/v1/google/status").json()["expired"], False)

    def test_a_network_failure_is_not_an_expired_session(self):
        from google.auth.exceptions import TransportError
        with self.refresh_fails(TransportError("offline")):
            status = self.client.get("/v1/google/status?check=true").json()
        self.assertEqual((status["connected"], status["expired"]), (True, False))

    def test_reconnecting_clears_the_expired_mark(self):
        google.expired_marker().touch()
        google.TOKEN_FILE.unlink()
        google.pending["good"] = (time.monotonic() + 600, "verifier")
        self.client.cookies.set("google_oauth_state", "good")
        flow = Mock()
        flow.credentials.has_scopes.return_value = True
        with patch.object(google, "new_flow", return_value=flow), patch.object(google, "save_credentials"):
            self.client.get("/v1/google/callback?state=good&code=c", follow_redirects=False)
        self.assertFalse(google.expired_marker().exists())
