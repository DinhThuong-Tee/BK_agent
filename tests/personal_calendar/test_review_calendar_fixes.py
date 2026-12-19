"""System review 2026-11-18, calendar findings (F016, F018, F019, F055, F056, F058, F097, F098, F125, F127).

Google and Telegram are always mocked; token files live in a temporary folder.
"""
from datetime import datetime, timedelta
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from requests.exceptions import ConnectionError as RequestsConnectionError

from app import chat_store
from app.core.tasks.intent_schema import Intent
from app.skill_runtime.connections import google_calendar as google
from app.skill_runtime.personal_calendar import calendar_store as tg
from app.skill_runtime.personal_calendar import google_mirror
from app.skill_runtime.personal_calendar import calendar_turns
from app.skill_runtime.personal_calendar.task_calendar import CalendarTaskMixin
from mcp_servers.services.study_profile import private_graph
from mcp_servers.services.study_profile import schedule_times
from tests.personal_calendar import test_calendar_store as base


def google_session_mock():
    """Patches for a google_session() whose AuthorizedSession is a Mock; returns (patches, session)."""
    factory = patch("google.auth.transport.requests.AuthorizedSession")
    return [patch.object(google, "credentials", return_value=Mock()), patch.object(google, "save_credentials"), factory]


class GoogleConnectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.patches = [patch.object(google, "CLIENT_FILE", root / "client.json"),
                        patch.object(google, "TOKEN_FILE", root / "token.bin")]
        for item in self.patches:
            item.start()
        google.pending.clear()
        google.destinations.clear()
        app = FastAPI()
        app.include_router(google.router)
        self.client = TestClient(app, base_url="http://127.0.0.1:8000")

    def tearDown(self):
        self.client.close()
        google.pending.clear()
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def session(self):
        patches = google_session_mock()
        started = [item.start() for item in patches]
        for item in patches:
            self.addCleanup(item.stop)
        return started[2].return_value.__enter__.return_value

    # F016: a read Google cannot answer keeps the draft (GoogleUnreachable), it is not an unknown write.
    def test_read_phase_network_failure_or_5xx_is_unreachable(self):
        session = self.session()
        session.get.side_effect = RequestsConnectionError("down")
        with self.assertRaises(google.GoogleUnreachable):
            google.read_calendar(datetime.fromisoformat("2026-10-22T00:00:00+07:00"),
                                 datetime.fromisoformat("2026-10-23T00:00:00+07:00"))
        busy = Mock(status_code=503)
        session.get.side_effect = None
        session.get.return_value = busy
        with self.assertRaises(google.GoogleUnreachable):
            google.resolve_private_events([{"id": str(uuid4()), "title": "Giải tích"}])

    # F017 (part 2): a timed Google event marked free keeps its transparency, so it is not a conflict.
    def test_free_google_event_is_not_a_conflict(self):
        session = self.session()
        page = {"items": [{"id": "free", "summary": "Giờ rảnh", "transparency": "transparent",
                           "start": {"dateTime": "2026-11-03T13:00:00+07:00"}, "end": {"dateTime": "2026-11-03T15:00:00+07:00"}},
                          {"id": "loc", "summary": "Ở nhà", "eventType": "workingLocation",
                           "start": {"dateTime": "2026-11-03T13:00:00+07:00"}, "end": {"dateTime": "2026-11-03T15:00:00+07:00"}}]}
        session.get.return_value = Mock(status_code=200, json=Mock(return_value=page))
        remote = google.read_calendar(datetime.fromisoformat("2026-11-03T00:00:00+07:00"),
                                      datetime.fromisoformat("2026-11-04T00:00:00+07:00"))
        self.assertEqual([item["transparency"] for item in remote], ["transparent", None])
        self.assertEqual(remote[1]["eventType"], "workingLocation")
        event = {"id": str(uuid4()), "title": "Viết báo cáo", "day": "2026-11-03", "start": "13:30:00", "end": "14:30:00",
                 "room": "Ở nhà", "reminder_minutes": 30, "category": "work", "status": "tentative"}
        with patch.object(private_graph, "DB_PATH", Path(self.temp.name) / "graph.sqlite3"):
            self.assertEqual(private_graph.check_schedule_conflicts([event], remote)["conflicts"], [])

    # F125: the first connection failure stops the batch; nothing else is tried.
    def test_batch_stops_at_first_network_failure(self):
        session = self.session()
        session.delete.side_effect = RequestsConnectionError("down")
        events = [{"id": f"remote-{index}", "title": f"Lịch {index}"} for index in range(3)]
        result = google.remove_calendar_events(events)
        self.assertEqual([item["status"] for item in result], ["failed"] * 3)
        self.assertEqual(session.delete.call_count, 1)
        session.get.side_effect = RequestsConnectionError("down")
        published = google.publish_chat_events([{"id": str(uuid4()), "title": "A"}, {"id": str(uuid4()), "title": "B"}])
        self.assertEqual([item["status"] for item in published], ["failed", "failed"])
        self.assertEqual(session.get.call_count, 1)

    # Deleting one occurrence re-tags the whole series: the next occurrences are retried with the fresh etag
    # when their title and times still match, and stay "changed" when the student really edited them.
    def test_series_occurrences_retry_after_sibling_delete(self):
        session = self.session()
        start = {"dateTime": "2026-12-16T08:00:00+07:00"}
        end = {"dateTime": "2026-12-16T08:30:00+07:00"}
        events = [{"id": "s_1", "title": "Đi làm", "etag": "v1", "recurring_event_id": "s", "start": start, "end": end},
                  {"id": "s_2", "title": "Đi làm", "etag": "v1", "recurring_event_id": "s", "start": start, "end": end},
                  {"id": "s_3", "title": "Đi làm", "etag": "v1", "recurring_event_id": "s", "start": start, "end": end}]
        session.delete.side_effect = [Mock(status_code=204), Mock(status_code=412), Mock(status_code=204),
                                      Mock(status_code=412)]
        same = {"etag": "v2", "summary": "Đi làm", "start": start, "end": end}
        edited = {"etag": "v3", "summary": "Đi làm", "start": start, "end": {"dateTime": "2026-12-16T09:00:00+07:00"}}
        session.get.side_effect = [Mock(status_code=200, json=Mock(return_value=same)),
                                   Mock(status_code=200, json=Mock(return_value=edited))]
        result = google.remove_calendar_events(events)
        self.assertEqual([item["status"] for item in result], ["deleted", "deleted", "changed"])
        self.assertEqual(session.delete.call_args_list[2].kwargs["headers"], {"If-Match": "v2"})

    def test_batch_deadline_leaves_the_rest_untried(self):
        session = self.session()
        session.delete.return_value = Mock(status_code=204)
        with patch.object(google, "BATCH_DEADLINE", -1):
            result = google.remove_calendar_events([{"id": "one", "title": "Một"}])
        self.assertEqual(result[0]["status"], "failed")
        session.delete.assert_not_called()

    # F098: the code exchange runs without the lock.
    def test_callback_exchanges_the_code_without_the_lock(self):
        google.pending["good"] = (time.monotonic() + 600, "verifier")
        self.client.cookies.set("google_oauth_state", "good")
        free = []

        def fetch_token(**kwargs):
            other = threading.Thread(target=lambda: free.append(google.lock.acquire(timeout=1) and (google.lock.release() or True)))
            other.start()
            other.join()
        flow = Mock()
        flow.fetch_token.side_effect = fetch_token
        flow.credentials.has_scopes.return_value = True
        with patch.object(google, "new_flow", return_value=flow), patch.object(google, "save_credentials") as save:
            response = self.client.get("/v1/google/callback?state=good&code=c", follow_redirects=False)
        self.assertEqual(free, [True])
        save.assert_called_once()
        self.assertEqual(response.headers["location"], "/?google=connected")

    # F097: a session started before a disconnect + new sign-in never overwrites the new account's token.
    def test_old_session_does_not_overwrite_a_new_token(self):
        google.TOKEN_FILE.write_bytes(b"old-account")

        def reconnect_meanwhile(*args, **kwargs):
            google.TOKEN_FILE.write_bytes(b"new-account")
            return Mock(status_code=200, json=Mock(return_value={"items": []}))
        session = self.session()
        session.get.side_effect = reconnect_meanwhile
        google.read_calendar(datetime.fromisoformat("2026-10-22T00:00:00+07:00"),
                             datetime.fromisoformat("2026-10-23T00:00:00+07:00"))
        google.save_credentials.assert_not_called()
        self.assertEqual(google.TOKEN_FILE.read_bytes(), b"new-account")

    # F056: "connected" needs a usable token; a revoked one (invalid_grant) is removed.
    def test_status_needs_a_refreshable_token(self):
        google.TOKEN_FILE.write_bytes(b"unreadable")
        self.assertFalse(self.client.get("/v1/google/status").json()["connected"])
        google.local_secrets.save(google.TOKEN_FILE, {"token": "t"})
        self.assertFalse(self.client.get("/v1/google/status").json()["connected"])
        google.local_secrets.save(google.TOKEN_FILE, {"token": "t", "refresh_token": "r"})
        self.assertTrue(self.client.get("/v1/google/status").json()["connected"])

    def test_invalid_grant_forgets_the_token(self):
        from google.auth.exceptions import RefreshError
        google.local_secrets.save(google.TOKEN_FILE, {"token": "t", "refresh_token": "r", "client_id": "c",
                                                      "client_secret": "s"})
        with patch("google.oauth2.credentials.Credentials.refresh",
                   side_effect=RefreshError("invalid_grant: Token has been expired or revoked.", {})), \
                patch("google.oauth2.credentials.Credentials.valid", new=False):
            with self.assertRaises(HTTPException) as caught:
                google.credentials()
        self.assertEqual(caught.exception.status_code, 401)
        self.assertFalse(google.TOKEN_FILE.exists())


class Agent(CalendarTaskMixin):
    default_calendar_provider = "google"


class GoogleDeleteTaskTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        token = root / "token.bin"
        token.write_bytes(b"x")
        self.patches = [patch.object(google, "TOKEN_FILE", token),
                        patch.object(private_graph, "DB_PATH", root / "graph.sqlite3"),
                        patch.object(chat_store, "put_state")]
        for item in self.patches:
            item.start()
        self.agent = Agent()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def confirmed_delete(self, targets):
        intent = Intent(action="calendar_delete", calendar_provider="google", query="Học")
        return intent, {"pending": {"id": str(uuid4()), "intent": intent.model_dump(mode="json"),
                                    "delete_targets": targets, "confirmed": True}}

    # F018: a number from the local (Telegram/profile) listing is not a Google event.
    def test_google_delete_refuses_a_number_from_a_local_listing(self):
        intent = Intent(action="calendar_delete", calendar_provider="google", target_index=1)
        listed = [{"id": "e@2026-10-23T10:30:00+07:00", "local_id": "e", "title": "Họp",
                   "start": {"dateTime": "2026-10-23T10:30:00+07:00"}, "calendar_provider": "local"}]
        state = {"pending": {"id": str(uuid4()), "intent": intent.model_dump(mode="json")}, "listed": listed}
        with patch.object(google, "remove_calendar_events") as remove, patch.object(google, "read_calendar") as read:
            result = self.agent.calendar(intent, state, "session")
        remove.assert_not_called()
        read.assert_not_called()
        self.assertEqual(result.task_status, "needs_information")
        self.assertIn("không phải lịch Google", result.answer)

    # F019: deleting one instance of an app-made weekly event skips that date in the local copy.
    def test_deleting_one_google_instance_skips_it_locally(self):
        local_id = str(uuid4())
        weekly = {"id": local_id, "title": "Học nhóm", "day": "2026-11-02", "start": "08:00:00", "end": "09:00:00",
                  "room": "D9", "reminder_minutes": 15, "category": "study", "status": "confirmed",
                  "recurrence": ["RRULE:FREQ=WEEKLY;BYDAY=MO"]}
        private_graph.index_event(weekly)
        remote_id = "sr" + local_id.replace("-", "") + "_20261109T010000Z"
        target = {"id": remote_id, "title": "Học nhóm", "local_id": local_id, "recurring_event_id": "sr" + local_id.replace("-", ""),
                  "original_start": "2026-11-09T08:00:00+07:00", "start": {"dateTime": "2026-11-09T08:00:00+07:00"}}
        intent, state = self.confirmed_delete([target])
        with patch.object(google, "remove_calendar_events", return_value=[{"id": remote_id, "title": "Học nhóm", "status": "deleted"}]):
            result = self.agent.calendar(intent, state, "session")
        self.assertEqual(result.task_status, "done")
        saved = next(event for event in private_graph.schedule() if event["id"] == local_id)
        self.assertEqual(saved["excluded_starts"], ["2026-11-09T08:00:00+07:00"])
        begin = datetime.fromisoformat("2026-11-02T00:00:00+07:00")
        days = [start.date().isoformat() for start, _ in schedule_times.occurrences(saved, begin, begin + timedelta(days=15))]
        self.assertEqual(days, ["2026-11-02", "2026-11-16"])

    # F055: 412 (changed on Google) ends the draft instead of looping on "tiếp tục".
    def test_changed_event_is_reported_not_retried(self):
        target = {"id": "remote", "title": "Học", "etag": "v1"}
        intent, state = self.confirmed_delete([target])
        with patch.object(google, "remove_calendar_events", return_value=[{"id": "remote", "title": "Học", "status": "changed"}]):
            result = self.agent.calendar(intent, state, "session")
        self.assertIsNone(state["pending"])
        self.assertEqual(result.task_status, "needs_information")
        self.assertIn("đã thay đổi trên Google", result.answer)


if __name__ == "__main__":
    unittest.main()



class GoogleMirrorOfTelegramEditsTests(unittest.TestCase):
    """Edits and deletes of a reminder that is also on Google (google_copy) reach its Google copy."""

    def series(self, **extra):
        return {"id": str(uuid4()), "title": "Ôn thi", "room": "", "status": "confirmed", "category": "study",
                "day": "2026-12-01", "start": "19:00:00", "end": "20:00:00", "reminder_minutes": 15,
                "recurrence": ["RRULE:FREQ=WEEKLY;BYDAY=TU;UNTIL=20261231T165959Z"], **extra}

    def test_deleted_occurrences_become_exdates(self):
        event = self.series(excluded_starts=["2026-12-08T19:00:00+07:00", "2026-12-15T19:00:00+07:00"])
        body = google.event_body(event)
        self.assertEqual(body["recurrence"][-1], "EXDATE;TZID=Asia/Ho_Chi_Minh:20261208T190000,20261215T190000")
        self.assertEqual(event["recurrence"], ["RRULE:FREQ=WEEKLY;BYDAY=TU;UNTIL=20261231T165959Z"])

    def test_whole_delete_removes_the_google_copy(self):
        event = self.series(google_copy=True)
        with patch.object(tg, "all_events", return_value=[]), \
                patch.object(google, "resolve_private_events", return_value=[{"id": "x", "title": "Ôn thi"}]) as resolve, \
                patch.object(google, "remove_calendar_events", return_value=[{"id": "x", "title": "Ôn thi", "status": "deleted"}]), \
                patch.object(google, "publish_chat_events") as publish:
            note = Agent().mirror_delete({event["id"]: event})
        resolve.assert_called_once_with([{"id": event["id"], "title": "Ôn thi"}])
        publish.assert_not_called()
        self.assertIn("Đã xóa cả bản trên Google Calendar", note)

    def test_one_occurrence_delete_updates_the_google_series(self):
        before = self.series(google_copy=True)
        after = {**before, "excluded_starts": ["2026-12-08T19:00:00+07:00"]}
        with patch.object(tg, "all_events", return_value=[after]), \
                patch.object(google, "remove_calendar_events") as remove, \
                patch.object(google, "publish_chat_events", return_value=[{"id": after["id"], "title": "Ôn thi", "status": "updated"}]) as publish:
            note = Agent().mirror_delete({before["id"]: before})
        publish.assert_called_once_with([after], force=False)
        remove.assert_not_called()
        self.assertIn("Đã cập nhật trên Google Calendar", note)

    def test_nothing_mirrored_means_no_google_call(self):
        with patch.object(google, "google_session") as session:
            self.assertEqual(Agent().mirror_delete({}), "")
        session.assert_not_called()

    def test_edit_on_google_is_not_overwritten(self):
        event = self.series(google_copy=True)
        with patch.object(google, "publish_chat_events", return_value=[{"id": event["id"], "title": "Ôn thi", "status": "changed"}]):
            self.assertIn("Không ghi đè vì đã được sửa trên Google", Agent.copy_to_google([event], updating=True))

    def test_google_down_keeps_the_local_delete(self):
        event = self.series(google_copy=True)
        with patch.object(tg, "all_events", return_value=[]), \
                patch.object(google, "resolve_private_events", side_effect=google.GoogleUnreachable("offline")):
            self.assertIn("Chưa xóa trên Google Calendar", Agent().mirror_delete({event["id"]: event}))


class GoogleRetryTests(unittest.TestCase):
    """A Google copy left behind is sent again with 'tiếp tục', from what this machine holds then."""

    def event(self, **extra):
        return {"id": str(uuid4()), "title": "Đi tắm", "room": "", "status": "confirmed", "category": "personal",
                "day": "2026-12-01", "start": "19:15:00", "end": "19:45:00", "reminder_minutes": 15,
                "google_copy": True, **extra}

    def test_failed_copy_is_kept_and_sent_again_as_it_is_now(self):
        saved = self.event()
        state, retry = {}, []
        with patch.object(google, "publish_chat_events", side_effect=google.GoogleUnreachable("offline")):
            note = Agent.copy_to_google([saved], retry=retry) + Agent.keep_google_retry(state, retry)
        self.assertIn("tiếp tục", note)
        self.assertEqual(state[google_mirror.GOOGLE_RETRY], [{"id": saved["id"], "title": "Đi tắm"}])
        moved = {**saved, "start": "20:00:00", "end": "20:30:00"}
        with patch.object(tg, "all_events", return_value=[moved]), \
                patch.object(google, "publish_chat_events", return_value=[{"id": saved["id"], "title": "Đi tắm", "status": "created"}]) as publish:
            answer = Agent().resume_idle(state)
        publish.assert_called_once_with([moved], force=False)
        self.assertEqual(answer.task_status, "done")
        self.assertNotIn(google_mirror.GOOGLE_RETRY, state)

    def test_deleted_here_meanwhile_is_deleted_on_google(self):
        state = {google_mirror.GOOGLE_RETRY: [{"id": str(uuid4()), "title": "Đi tắm"}]}
        with patch.object(tg, "all_events", return_value=[]), \
                patch.object(google, "resolve_private_events", return_value=[{"id": "x", "title": "Đi tắm"}]), \
                patch.object(google, "remove_calendar_events", return_value=[{"id": "x", "title": "Đi tắm", "status": "deleted"}]) as remove, \
                patch.object(google, "publish_chat_events") as publish:
            Agent().resume_idle(state)
        remove.assert_called_once()
        publish.assert_not_called()

    def test_still_failing_stays_for_the_next_try(self):
        saved = self.event()
        state = {google_mirror.GOOGLE_RETRY: [{"id": saved["id"], "title": "Đi tắm"}]}
        with patch.object(tg, "all_events", return_value=[saved]), \
                patch.object(google, "publish_chat_events", return_value=[{"id": saved["id"], "title": "Đi tắm", "status": "failed"}]):
            answer = Agent().resume_idle(state)
        self.assertEqual(answer.task_status, "partial")
        self.assertEqual(state[google_mirror.GOOGLE_RETRY], [{"id": saved["id"], "title": "Đi tắm"}])

    def test_a_held_agent_run_takes_tiep_tuc_before_the_retry(self):
        """skills review 2026-12-08: "tiếp tục" for an interrupted agent run used to write to Google instead."""
        saved = self.event()
        state = {google_mirror.GOOGLE_RETRY: [{"id": saved["id"], "title": "Đi tắm"}],
                 "agent_run": {"status": "interrupted"}}
        with patch.object(tg, "all_events", return_value=[saved]), \
                patch.object(google, "publish_chat_events") as publish:
            self.assertIsNone(Agent().resume_idle(state))
        publish.assert_not_called()
        self.assertIn(google_mirror.GOOGLE_RETRY, state)  # still there once the run is done

    def test_an_old_retry_list_is_dropped_not_sent(self):
        saved = self.event()
        state, retry = {}, [{"id": saved["id"], "title": "Đi tắm"}]
        then = datetime(2026, 12, 1, 9, 0, tzinfo=google_mirror.LOCAL_TZ)
        with patch.object(google_mirror, "now_local", return_value=then):
            Agent.keep_google_retry(state, retry)
        later = then + timedelta(hours=google_mirror.RETRY_HOURS + 1)
        with patch.object(google_mirror, "now_local", return_value=later), \
                patch.object(tg, "all_events", return_value=[saved]), \
                patch.object(google, "publish_chat_events") as publish:
            Agent().resume_idle(state)
        publish.assert_not_called()
        self.assertNotIn(google_mirror.GOOGLE_RETRY, state)
        self.assertNotIn(google_mirror.GOOGLE_RETRY_AT, state)


class EditedOnGoogleTests(unittest.TestCase):
    """skill_specs 7.3 E4: an edit made on Google since the app's last write is seen (stored etag), shown, and only
    overwritten when the student says "ghi đè lên Google"."""

    def event(self, **extra):
        return {"id": str(uuid4()), "title": "Đi tắm", "room": "", "status": "confirmed", "category": "personal",
                "day": "2026-12-01", "start": "19:15:00", "end": "19:45:00", "reminder_minutes": 15, **extra}

    def session(self, remote_etag):
        session = Mock()
        session.get.return_value.status_code = 200
        session.get.return_value.json.return_value = {
            "etag": remote_etag, "summary": "Đi tắm (dời)", "start": {"dateTime": "2026-12-01T21:00:00+07:00"},
            "end": {"dateTime": "2026-12-01T21:30:00+07:00"},
            "extendedProperties": {"private": {"student_rag_id": self._id}}}
        session.patch.return_value.status_code = 200
        session.patch.return_value.json.return_value = {"etag": '"v3"'}
        return session

    def test_an_edit_on_google_is_seen_and_shown(self):
        event = self.event(google_etag='"v1"')
        self._id = event["id"]
        session, out = self.session('"v2"'), {}
        self.assertEqual(google.publish_event(session, event, out=out), "changed")
        session.patch.assert_not_called()
        self.assertEqual(out["remote"]["title"], "Đi tắm (dời)")
        line = Agent.remote_line({"title": "Đi tắm", "remote": out["remote"]})
        self.assertEqual(line, "Đi tắm: “Đi tắm (dời)”, 01/12 21:00–21:30")

    def test_unchanged_on_google_is_written_and_its_new_etag_kept(self):
        event = self.event(google_etag='"v1"')
        self._id = event["id"]
        out = {}
        self.assertEqual(google.publish_event(self.session('"v1"'), event, out=out), "updated")
        self.assertEqual(out["etag"], '"v3"')

    def test_force_writes_over_the_edit(self):
        event = self.event(google_etag='"v1"')
        self._id = event["id"]
        session = self.session('"v2"')
        self.assertEqual(google.publish_event(session, event, force=True), "updated")
        self.assertEqual(session.patch.call_args.kwargs["headers"], {"If-Match": '"v2"'})

    def test_ghi_de_answers_the_question(self):
        saved = self.event(google_copy=True, google_etag='"v1"')
        state = {}
        changed = [{"id": saved["id"], "title": "Đi tắm", "status": "changed", "remote": {}}]
        overwrite = []
        with patch.object(google, "publish_chat_events", return_value=changed), patch.object(tg, "set_google_etags"):
            note = Agent.copy_to_google([saved], updating=True, overwrite=overwrite) + Agent.keep_google_overwrite(state, overwrite)
        self.assertIn("ghi đè lên Google", note)
        intent = Intent(action="clarify", clarification="?")
        Agent().before_intent(intent, state, "ghi đè lên Google", "")
        self.assertEqual(intent.action, "resume")
        written = [{"id": saved["id"], "title": "Đi tắm", "status": "updated", "etag": '"v3"'}]
        with patch.object(tg, "all_events", return_value=[saved]), patch.object(tg, "set_google_etags") as kept,                 patch.object(google, "publish_chat_events", return_value=written) as publish:
            answer = Agent().resume_idle(state)
        publish.assert_called_once_with([saved], force=True)
        kept.assert_called_once_with({saved["id"]: '"v3"'})
        self.assertEqual(answer.task_status, "done")
        self.assertNotIn(google_mirror.GOOGLE_OVERWRITE, state)

    def test_a_copy_edited_on_google_is_not_deleted(self):
        event = self.event(google_copy=True, google_etag='"v1"')
        google_id = "sr" + event["id"].replace("-", "")
        with patch.object(google, "resolve_private_events", return_value=[{"id": google_id, "title": "Đi tắm", "etag": '"v2"'}]),                 patch.object(google, "remove_calendar_events", return_value=[]) as remove:
            note = Agent.remove_from_google([event])
        remove.assert_called_once_with([])
        self.assertIn("Chưa xóa trên Google vì vừa được sửa ở đó", note)


class CreateAnywayWordsTests(unittest.TestCase):
    """skills review 2026-12-08: "không sao" / "không đổi" anywhere used to accept an overlap; only alone now."""

    def turn(self, text):
        state = {"pending": {"id": "t", "intent": {"action": "calendar_add", "events": [{"title": "Nghe nhạc"}]}}}
        intent = Intent(action="clarify", clarification="?")
        Agent().before_intent(intent, state, text, "")
        return bool(state.get(calendar_turns.ALLOW_CONFLICT_TURN))

    def test_alone_they_accept_the_overlap(self):
        for text in ("không sao", "Không sao đâu.", "ok không đổi", "vẫn tạo", "tạo thêm đi"):
            with self.subTest(text=text):
                self.assertTrue(self.turn(text))

    def test_inside_a_change_they_do_not(self):
        for text in ("không sao, đổi sang 8h", "không đổi ngày nhưng lùi sang 9h", "nếu không sao thì dời sang chiều"):
            with self.subTest(text=text):
                self.assertFalse(self.turn(text))


class ReminderChannelTests(unittest.TestCase):
    """Only Google Calendar reminds: a new event goes there too whenever Google is connected when it is drafted."""
    setUp = base.CalendarStoreTests.setUp
    tearDown = base.CalendarStoreTests.tearDown
    ask = base.CalendarStoreTests.ask
    EVENT = {"title": "Đi tắm", "day": "2026-10-23", "start": "19:15"}

    def test_connected_the_event_is_saved_here_and_on_google_whatever_channel_is_named(self):
        for question in ("nhắc tôi đi tắm 19h15 tối nay", "nhắc tôi đi tắm 19h15 qua Telegram", "thêm vào Google Calendar 19h15 đi tắm"):
            with self.subTest(question=question), patch.object(google, "has_session", return_value=True), \
                    patch.object(google, "publish_chat_events",
                                 side_effect=lambda events, **_: [{"id": e["id"], "title": e["title"], "status": "created"} for e in events]) as publish:
                preview = self.ask({"action": "calendar_add", "events": [self.EVENT]}, question)
                self.assertIn("thêm vào Google Calendar để nhắc", preview.answer)
                self.assertNotIn("không có thông báo nhắc", preview.answer)
                self.assertEqual(self.ask({"action": "confirm"}, "chốt").task_status, "done")
                publish.assert_called_once()
                [saved] = tg.all_events()
                self.assertTrue(saved["google_copy"])
                tg.remove_events([saved["id"]])
                private_graph.remove_event(saved["id"])

    def test_signing_in_before_chot_puts_the_waiting_draft_on_google(self):
        with patch.object(google, "has_session", return_value=False):
            preview = self.ask({"action": "calendar_add", "events": [self.EVENT]}, "nhắc tôi đi tắm 19h15")
        self.assertIn("Google Calendar chưa kết nối", preview.answer)
        with patch.object(google, "has_session", return_value=True):
            again = self.ask({"action": "resume"}, "tiếp tục")
        self.assertIn("thêm vào Google Calendar để nhắc", again.answer)

    def test_an_edit_of_an_event_not_on_google_says_nothing_will_remind(self):
        tg.save_events([self.event])
        with patch.object(google, "has_session", return_value=True):
            self.ask({"action": "calendar_list"}, "đọc lịch")
            preview = self.ask({"action": "calendar_update", "target_index": 1, "events": [{"start": "11:30"}]}, "sửa số 1 sang 11h30")
        self.assertIn("chưa có trên Google Calendar nên sẽ không có thông báo nhắc", preview.answer)
