import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app import chat_store
from app.core.tasks import intents as task_intents
from app.core.tasks import calendar_rules
from app.skill_runtime.connections import google_calendar
from mcp_servers.services.study_profile import private_graph
from mcp_servers.services.study_profile import course_checks
from app.core.chat.routes import router
from app.core.tasks.task_agent import TaskAgent, prepare_events
from app.schemas import ChatRequest
from app.core.tasks.intent_schema import Intent


class ConversationTaskTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.patches = [patch.object(chat_store, "DB_PATH", root / "chat.sqlite3"),
                        patch('app.core.tasks.task_agent.DEFAULT_CALENDAR_PROVIDER', 'google'),
                        patch.object(private_graph, "DB_PATH", root / "graph.sqlite3"),
                        patch.object(course_checks, "academic_check", return_value={"missing": [], "failures": []}),
                        patch.object(google_calendar, "read_calendar", return_value=[]),
                        patch.object(google_calendar, "TOKEN_FILE", root / "token.bin"),
                        patch.object(google_calendar, "CLIENT_FILE", root / "client.json"),
                        patch("mcp_servers.services.academic_registration.timetable.FOLDER", root / "tkb"),
                        patch("app.skill_runtime.academic_registration.task_registration.portal.run", side_effect=AssertionError("portal needs 'chốt'")),
                        patch("app.core.tasks.task_agent.now_local", return_value=datetime.fromisoformat("2026-10-22T10:00:00+07:00"))]
        for item in self.patches:
            item.start()
        self.session = uuid4()
        self.agent = TaskAgent()
        self.event = {"title": "Viết báo cáo", "day": "2026-10-23", "start": "14:00", "end": "16:00", "reminder_minutes": 20}
        self.remote = {"id": "remote-1", "title": "Viết báo cáo", "start": {"dateTime": "2026-10-23T14:00:00+07:00"}, "etag": "v1", "local_id": None}

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def connected(self):
        google_calendar.TOKEN_FILE.write_bytes(b"test-only")

    def ask(self, intent, text="Thêm lịch", request_id=None, attachment_id=None):
        pending = chat_store.get_state(str(self.session)).get('pending')
        if intent.get('action') == 'confirm' and pending:
            self.last_draft_id = pending['id']
        draft_id = getattr(self, 'last_draft_id', None) if intent.get('action') == 'confirm' else None
        request = ChatRequest(question=text, session_id=self.session, request_id=request_id or uuid4(), attachment_id=attachment_id, draft_id=draft_id)
        with patch.object(task_intents, "extract", return_value=Intent.model_validate(intent)):
            return self.agent.handle(request)

    def successful_publish(self, events):
        return [{"id": event["id"], "title": event["title"], "status": "created"} for event in events]

    def test_calendar_command_with_advisory_words_in_title_is_still_a_task(self):
        for text in ['Tạo lịch cá nhân: 10h30 ngày mai họp với thầy hướng dẫn', 'Thêm lịch họp hướng dẫn ngày mai 10h30', 'Giúp tôi tạo lịch họp quy trình ngày mai 10h30']:
            with self.subTest(text=text):
                self.assertTrue(task_intents.is_task(text))
                self.assertEqual(calendar_rules.calendar_command(text), 'calendar_add')
                result = self.ask({'action': 'advisory'}, text)
                self.assertIsNone(result)  # Routing respects the semantic decision rather than forcing by keywords.
                result = self.ask({'action': 'calendar_add'}, text)
                self.assertEqual(result.task_status, 'needs_information')

    def test_google_offline_is_not_reported_as_disconnected(self):
        self.connected()
        with patch.object(google_calendar, "read_calendar", side_effect=google_calendar.GoogleUnreachable()):
            result = self.ask({"action": "calendar_list"}, "Đọc lịch Google tuần này")
        self.assertEqual(result.task_status, "unavailable")
        self.assertIn("mất mạng", result.answer)
        self.assertNotIn("connect_google", json.dumps(result.actions))  # no "log in again" for a network failure

    def test_credentials_tell_a_network_failure_from_an_expired_session(self):
        from google.auth.exceptions import RefreshError, TransportError

        class Stale:
            valid = False

            def __init__(self, error):
                self.error = error

            def refresh(self, request):
                raise self.error
        for error, status in ((TransportError("offline"), 503), (RefreshError("invalid_grant"), 401)):
            with self.subTest(error=type(error).__name__), \
                 patch.object(google_calendar.local_secrets, "load", return_value={"refresh_token": "r"}), \
                 patch("google.oauth2.credentials.Credentials.from_authorized_user_info", return_value=Stale(error)):
                with self.assertRaises(HTTPException) as caught:
                    google_calendar.credentials()
            self.assertEqual(caught.exception.status_code, status)

    def test_how_to_questions_remain_advisory(self):
        for text in ['Hướng dẫn tạo lịch cá nhân', 'Quy trình đăng ký học phần là gì?', 'Điều kiện xét tốt nghiệp là gì?']:
            with self.subTest(text=text):
                self.assertIsNone(calendar_rules.calendar_command(text))
                self.assertFalse(task_intents.is_task(text))

    def test_unsupported_google_update_cannot_fall_through_to_delete(self):
        with patch.object(google_calendar, 'remove_calendar_events') as remove:
            result = self.ask({'action': 'calendar_update', 'calendar_provider': 'google', 'query': 'Họp'}, 'Sửa lịch Google')
        self.assertEqual(result.task_status, 'needs_information')
        remove.assert_not_called()

    def test_natural_request_without_routing_keywords_reaches_understanding(self):
        text = 'Sáng mai tám rưỡi mình có buổi chạy bộ, nhớ báo sớm mười phút nhé'
        with patch.object(task_intents, 'extract', return_value=Intent(action='calendar_add', calendar_provider='telegram', events=[{'title': 'Chạy bộ', 'day': '2026-10-23', 'start': '08:30', 'reminder_minutes': 10}])) as extract:
            result = self.agent.handle(ChatRequest(question=text, session_id=self.session, request_id=uuid4()))
        extract.assert_called_once()
        self.assertEqual(result.task_status, 'awaiting_confirmation')

    def test_semantic_new_task_does_not_reuse_previous_draft_id(self):
        self.ask({'action': 'calendar_add', 'events': [self.event]})
        previous = chat_store.get_state(str(self.session))['pending']['id']
        self.ask({'action': 'calendar_add', 'continuation': False, 'events': [{**self.event, 'title': 'Việc khác'}]})
        self.assertNotEqual(chat_store.get_state(str(self.session))['pending']['id'], previous)

    def test_text_attachment_is_decoded_and_scoped_to_chat(self):
        app = FastAPI(); app.include_router(router)
        client = TestClient(app)
        text = "Tên môn,mã học phần\nTin học,IT1110"
        with patch('app.skill_runtime.document_reader.attachments.read_image_bytes') as ocr:
            response = client.post(f'/v1/chat/attachments?session_id={self.session}', content=text.encode('utf-8-sig'), headers={'Content-Type': 'text/csv; charset=utf-8'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['text'], text)
        ocr.assert_not_called()
        result = self.ask({'action': 'clarify'}, attachment_id=response.json()['attachment_id'])
        self.assertNotEqual(result.task_status, 'unavailable')

    def test_attachment_rejects_unsupported_empty_invalid_and_oversized_text(self):
        app = FastAPI(); app.include_router(router)
        client = TestClient(app)
        for media, data, expected in [('application/pdf', b'%PDF', 415), ('text/plain', b'', 422), ('text/plain', b'\xff', 422), ('text/plain', b'a\x00b', 422),('text/plain', b'a' * (8 * 1024 * 1024 + 1), 413)]:
            with self.subTest(media=media, size=len(data)):
                response = client.post(f'/v1/chat/attachments?session_id={self.session}', content=data, headers={'Content-Type': media})
                self.assertEqual(response.status_code, expected, response.text)

    def test_long_text_attachment_is_cut_not_refused(self):
        app = FastAPI(); app.include_router(router)
        client = TestClient(app)
        response = client.post(f'/v1/chat/attachments?session_id={self.session}', content=('ă' * 85_000).encode(), headers={'Content-Type': 'text/markdown'})
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertTrue(body['truncated'])
        self.assertEqual(len(chat_store.attachment_text(str(self.session), body['attachment_id'])), 30_000)
        short = client.post(f'/v1/chat/attachments?session_id={self.session}', content=b'abc', headers={'Content-Type': 'text/plain'})
        self.assertFalse(short.json()['truncated'])

    def test_missing_calendar_fields_are_asked_before_any_write(self):
        with patch.object(google_calendar, "publish_chat_events") as publish:
            result = self.ask({"action": "calendar_add", "events": [{"title": "Báo cáo", "start": "14:00"}]})
        self.assertEqual(result.task_status, "needs_information")
        self.assertIn("ngày", result.answer)
        self.assertNotIn("cần giờ kết thúc", result.answer)
        publish.assert_not_called()
        self.assertIsNotNone(chat_store.get_state(str(self.session))["pending"])

    def test_graph_conflict_needs_explicit_replace_and_keeps_history(self):
        first = {'action': 'index_document', 'facts': [{'code': 'MI1110', 'credits': 3, 'passed': False}]}
        self.assertEqual(self.ask(first, 'Ghi nhận MI1110 chưa đạt').task_status, 'awaiting_confirmation')
        self.assertEqual(self.ask({'action': 'confirm'}, 'Chốt').task_status, 'done')
        changed = {'action': 'index_document', 'facts': [{'code': 'mi-1110', 'passed': True}]}
        # The conflict shows in the preview (skill_specs 7.5 A1), so the first plain 'chốt' already asks again.
        preview = self.ask(changed, 'Cập nhật MI1110 đã đạt')
        self.assertEqual(preview.task_status, 'awaiting_confirmation')
        self.assertIn('passed: đã lưu False → mới True', preview.answer)
        self.assertIn('Bấm «Chốt thay thế (một lần)» bên dưới', preview.answer)
        self.assertEqual(self.ask({'action': 'confirm'}, 'Chốt').task_status, 'needs_information')
        self.assertIs(private_graph.node('course:MI1110')['data']['passed'], False)
        self.assertEqual(self.ask({'action': 'confirm'}, 'Chốt').task_status, 'needs_information')
        self.assertIs(private_graph.node('course:MI1110')['data']['passed'], False)
        self.assertEqual(self.ask({'action': 'confirm'}, 'Chốt thay thế').task_status, 'done')
        self.assertIs(private_graph.node('course:MI1110')['data']['passed'], True)
        with private_graph.connection() as conn:
            self.assertGreaterEqual(conn.execute("SELECT COUNT(*) FROM node_history WHERE node_id='course:MI1110'").fetchone()[0], 1)

    def test_start_only_calendar_event_can_be_confirmed_without_followup(self):
        self.connected()
        event = {'title': 'Đi họp với thầy', 'day': '2026-10-23', 'start': '10:30'}
        with patch.object(google_calendar, 'publish_chat_events', side_effect=self.successful_publish) as publish:
            result = self.ask({'action': 'calendar_add', 'events': [event]})
            self.assertEqual(result.task_status, 'awaiting_confirmation')
            self.assertIn('| 10:30 |', result.answer)
            self.assertIn('mặc định 30 phút', result.answer)
            publish.assert_not_called()
            result = self.ask({'action': 'confirm'}, 'Chốt lịch')
            self.assertEqual(result.task_status, 'done')
            prepared = publish.call_args.args[0][0]
            self.assertEqual(prepared['end'], '11:00:00')
            self.assertTrue(prepared['end_defaulted'])

    def test_start_only_near_midnight_and_weekly_recurrence(self):
        for event in [dict(title='Nhắc việc', day='2026-10-23', start='23:50'), dict(title='Nhắc việc', weekdays=[4], start='23:50')]:
            intent = Intent(action='calendar_add', events=[event])
            events, missing = prepare_events(intent, str(uuid4()), datetime.fromisoformat('2026-10-22T10:00:00+07:00'))
            self.assertFalse(missing)
            self.assertEqual(events[0]['end_day'], '2026-10-24')
            self.assertEqual(events[0]['end'], '00:20:00')
            self.assertEqual(google_calendar.event_body(events[0])['end']['dateTime'], '2026-10-24T00:20:00+07:00')

    def test_explicit_end_and_duration_override_default(self):
        for fields in [dict(end='12:00'), dict(duration_minutes=90)]:
            intent = Intent(action='calendar_add', events=[dict(title='Họp', day='2026-10-23', start='10:30', **fields)])
            events, missing = prepare_events(intent, str(uuid4()), datetime.fromisoformat('2026-10-22T10:00:00+07:00'))
            self.assertFalse(missing)
            self.assertEqual(events[0]['end'], '12:00:00')
            self.assertFalse(events[0].get('end_defaulted'))

    def test_followup_completes_task_and_creates_google_event(self):
        self.connected()
        self.ask({"action": "calendar_add", "events": [{"title": "Viết báo cáo"}]})
        with patch.object(google_calendar, "publish_chat_events", side_effect=self.successful_publish) as publish:
            plan = self.ask({"action": "calendar_add", "events": [self.event]}, "Ngày mai 14h đến 16h")
            self.assertEqual(plan.task_status, "awaiting_confirmation")
            publish.assert_not_called()
            result = self.ask({"action": "confirm"}, "Chốt lịch")
        self.assertEqual(result.task_status, "done")
        self.assertEqual(publish.call_args.args[0][0]["reminder_minutes"], 20)
        self.assertIsNone(chat_store.get_state(str(self.session))["pending"])

    def test_duplicate_request_is_replayed_without_second_write(self):
        self.connected()
        request_id = uuid4()
        with patch.object(google_calendar, "publish_chat_events", side_effect=self.successful_publish) as publish:
            self.ask({"action": "calendar_add", "events": [self.event]})
            first = self.ask({"action": "confirm"}, "Chốt lịch", request_id=request_id)
            second = self.ask({"action": "confirm"}, "Chốt lịch", request_id=request_id)
        self.assertEqual(first, second)
        publish.assert_called_once()
        with self.assertRaises(HTTPException) as caught:
            self.ask({"action": "calendar_add", "events": [self.event]}, "Thêm lịch khác", request_id=request_id)
        self.assertEqual(caught.exception.status_code, 409)

    def test_partial_retry_only_sends_failed_ids(self):
        self.connected()
        second = {**self.event, "title": "Họp", "day": "2026-10-24"}
        def partial(events):
            return [{"id": event["id"], "title": event["title"], "status": "created" if index == 0 else "failed"} for index, event in enumerate(events)]
        with patch.object(google_calendar, "publish_chat_events", side_effect=partial) as publish:
            self.ask({"action": "calendar_add", "events": [self.event, second]})
            first = self.ask({"action": "confirm"}, "Chốt lịch")
            failed_id = publish.call_args.args[0][1]["id"]
        self.assertEqual(first.task_status, "partial")
        with patch.object(google_calendar, "publish_chat_events", side_effect=self.successful_publish) as publish:
            result = self.ask({"action": "resume"}, "Tiếp tục")
        self.assertEqual(result.task_status, "done")
        self.assertEqual([event["id"] for event in publish.call_args.args[0]], [failed_id])

    def test_missing_google_configuration_preserves_the_task(self):
        self.ask({"action": "calendar_add", "events": [self.event]})
        result = self.ask({"action": "confirm"}, "Chốt lịch")
        self.assertEqual(result.task_status, "setup_required")
        self.assertIsNotNone(chat_store.get_state(str(self.session))["pending"]["prepared"])
        google_calendar.CLIENT_FILE.write_text("{}")
        result = self.ask({"action": "resume"}, "Tiếp tục")
        self.assertEqual(result.actions[0]["type"], "connect_google")

    def test_weekday_recurrence_gets_real_next_occurrence(self):
        intent = Intent(action="calendar_add", events=[{"title": "Tập thể dục", "start": "07:00", "duration_minutes": 30, "weekdays": [0, 2], "repeat_until": "2026-12-31"}])
        events, missing = prepare_events(intent, str(uuid4()), datetime.fromisoformat("2026-10-22T10:00:00+07:00"))
        self.assertFalse(missing)
        self.assertEqual(events[0]["day"], "2026-10-26")
        self.assertEqual(events[0]["end"], "07:30:00")
        self.assertIn("BYDAY=MO,WE", events[0]["recurrence"][0])
        self.assertIn("UNTIL=20261231T165959Z", events[0]["recurrence"][0])

    def test_unknown_weekday_and_invalid_time_cannot_create_events(self):
        for changes in [{"weekdays": [9]}, {"end": "12:00"}, {"day": None}]:
            intent = Intent(action="calendar_add", events=[{**self.event, **changes}])
            events, missing = prepare_events(intent, str(uuid4()), datetime.fromisoformat("2026-10-22T10:00:00+07:00"))
            self.assertFalse(events)
            self.assertTrue(missing)

    def test_read_uses_actual_google_calendar(self):
        self.connected()
        with patch.object(google_calendar, "read_calendar", return_value=[self.remote]) as read:
            result = self.ask({"action": "calendar_list", "from_day": "2026-10-22", "to_day": "2026-10-23"}, "Đọc lịch của tôi")
        self.assertIn("1. Viết báo cáo", result.answer)
        self.assertEqual(read.call_args.args[1].date().isoformat(), "2026-10-24")
        self.assertEqual(chat_store.get_state(str(self.session))["listed"][0]["id"], "remote-1")

    def test_ambiguous_deletion_asks_then_deletes_selected_id(self):
        self.connected()
        second = {**self.remote, "id": "remote-2"}
        with patch.object(google_calendar, "read_calendar", return_value=[self.remote, second]), patch.object(google_calendar, "remove_calendar_events") as remove:
            result = self.ask({"action": "calendar_delete", "query": "báo cáo"}, "Xóa lịch báo cáo")
            self.assertEqual(result.task_status, "needs_information")
            remove.assert_not_called()
        with patch.object(google_calendar, "remove_calendar_events", return_value=[{"id": "remote-2", "title": "Viết báo cáo", "status": "deleted"}]) as remove:
            result = self.ask({"action": "calendar_delete", "target_index": 2}, "Xóa số 2")
            self.assertEqual(result.task_status, "awaiting_confirmation")
            remove.assert_not_called()
            result = self.ask({"action": "confirm"}, "chốt")
        self.assertEqual(result.task_status, "done")
        remove.assert_called_once()
        self.assertEqual([event["id"] for event in remove.call_args.args[0]], ["remote-2"])

    def test_single_google_match_previews_before_delete(self):
        self.connected()
        with patch.object(google_calendar, "read_calendar", return_value=[self.remote]), \
             patch.object(google_calendar, "remove_calendar_events") as remove:
            result = self.ask({"action": "calendar_delete", "query": "báo cáo"}, "Xóa lịch báo cáo")
        self.assertEqual(result.task_status, "awaiting_confirmation")
        self.assertIn("Viết báo cáo", result.answer)
        self.assertIn("Bấm «Xác nhận xóa (một lần)» bên dưới", result.answer)
        remove.assert_not_called()

    def test_cancelled_google_delete_keeps_the_event(self):
        self.connected()
        with patch.object(google_calendar, "read_calendar", return_value=[self.remote]), \
             patch.object(google_calendar, "remove_calendar_events") as remove:
            self.ask({"action": "calendar_delete", "query": "báo cáo"}, "Xóa lịch báo cáo")
            draft_id = chat_store.get_state(str(self.session))["pending"]["id"]
            request = ChatRequest(question="hủy", session_id=self.session, request_id=uuid4(), draft_id=draft_id)
            with patch.object(task_intents, "extract", return_value=Intent(action="cancel")):
                result = self.agent.handle(request)
        self.assertIn("Đã hủy", result.answer)
        remove.assert_not_called()
        self.assertIsNone(chat_store.get_state(str(self.session))["pending"])

    def test_confirmed_google_delete_uses_the_previewed_snapshot(self):
        self.connected()
        later = {**self.remote, "id": "remote-new", "title": "Viết báo cáo (mới)"}
        with patch.object(google_calendar, "read_calendar", return_value=[self.remote]):
            self.ask({"action": "calendar_delete", "query": "báo cáo"}, "Xóa lịch báo cáo")
        deleted = [{"id": "remote-1", "title": "Viết báo cáo", "status": "deleted"}]
        with patch.object(google_calendar, "read_calendar", return_value=[self.remote, later]), \
             patch.object(google_calendar, "remove_calendar_events", return_value=deleted) as remove:
            result = self.ask({"action": "confirm"}, "chốt")
        self.assertEqual(result.task_status, "done")
        self.assertEqual([event["id"] for event in remove.call_args.args[0]], ["remote-1"])

    def test_partial_google_delete_retries_only_the_failed_event(self):
        self.connected()
        second = {**self.remote, "id": "remote-2"}
        with patch.object(google_calendar, "read_calendar", return_value=[self.remote, second]):
            self.ask({"action": "calendar_delete", "query": "báo cáo", "all_matches": True,
                      "from_day": "2026-10-22", "to_day": "2026-10-24"}, "Xóa hết lịch báo cáo tuần này")
        first_run = [{"id": "remote-1", "title": "Viết báo cáo", "status": "deleted"},
                     {"id": "remote-2", "title": "Viết báo cáo", "status": "failed"}]
        with patch.object(google_calendar, "remove_calendar_events", return_value=first_run):
            result = self.ask({"action": "confirm"}, "chốt")
        self.assertEqual(result.task_status, "partial")
        retry = [{"id": "remote-2", "title": "Viết báo cáo", "status": "deleted"}]
        with patch.object(google_calendar, "remove_calendar_events", return_value=retry) as remove:
            result = self.ask({"action": "resume"}, "tiếp tục")
        self.assertEqual(result.task_status, "done")
        self.assertEqual([event["id"] for event in remove.call_args.args[0]], ["remote-2"])

    def test_unscoped_delete_never_deletes_everything(self):
        self.connected()
        with patch.object(google_calendar, "read_calendar", return_value=[self.remote]), patch.object(google_calendar, "remove_calendar_events") as remove:
            result = self.ask({"action": "calendar_delete"}, "Xóa lịch")
        self.assertEqual(result.task_status, "needs_information")
        remove.assert_not_called()

    def test_course_and_class_codes_are_not_interchangeable(self):
        result = self.ask({"action": "class_register", "registrations": [{"course_code": "it1110", "title": "Tin học"}]}, "Đăng ký lịch học")
        self.assertEqual(result.task_status, "needs_information")
        self.assertIn("mã lớp", result.answer)

    def test_class_registration_previews_before_touching_the_portal(self):
        result = self.ask({"action": "class_register", "registrations": [{"class_code": "123456", "course_code": "it3083"}, {"class_code": "654321"}]}, "Đăng ký lớp 123456 (IT3083) và 654321")
        self.assertEqual(result.task_status, "awaiting_confirmation")
        self.assertIn("| 123456 | IT3083 |", result.answer)
        self.assertIn("| 654321 |", result.answer)
        self.assertIn("Bấm «Cho phép một lần» bên dưới", result.answer)
        self.assertIn("reCAPTCHA", result.answer)

    def test_course_registration_previews_before_touching_ctt_sis(self):
        result = self.ask({"action": "course_register", "registrations": [{"course_code": "it1110"}]}, "Đăng ký học phần it1110")
        self.assertEqual(result.task_status, "awaiting_confirmation")
        self.assertIn("| IT1110 |", result.answer)
        self.assertIn("ctt-sis", result.answer)
        self.assertIn("Bấm «Cho phép một lần» bên dưới", result.answer)
        pending = chat_store.get_state(str(self.session))["pending"]
        self.assertEqual(pending["selection"], [{"course_code": "IT1110"}])
        self.assertFalse(pending.get("confirmed"))

    def test_course_registration_checks_the_profile_for_the_semester_asked(self):
        result = self.ask({"action": "course_register", "registrations": [{"course_code": "it1110"}], "semester": "20261"},
                          "Đăng ký học phần it1110 kỳ 20261")
        self.assertEqual(result.task_status, "awaiting_confirmation")
        self.assertIn("kỳ 20261", result.answer)
        course_checks.academic_check.assert_called_with([{"course_code": "IT1110"}], "20261")  # P4: was always None

    def test_password_message_never_reaches_model_or_store(self):
        with patch.object(task_intents, "extract") as model:
            result = self.agent.handle(ChatRequest(question="mật khẩu: never-store-this", session_id=self.session, request_id=uuid4()))
        model.assert_not_called()
        self.assertNotIn("never-store-this", result.answer)
        self.assertFalse(chat_store.DB_PATH.exists())

    def test_image_ownership_and_followup_context(self):
        attachment = uuid4()
        chat_store.put_attachment(str(uuid4()), str(attachment), "private OCR")
        result = self.ask({"action": "clarify"}, attachment_id=attachment)
        self.assertEqual(result.task_status, "needs_information")
        chat_store.put_attachment(str(self.session), str(uuid4()), "other data")
        owned = uuid4()
        chat_store.put_attachment(str(self.session), str(owned), "IT1110 123456")
        self.ask({"action": "clarify"}, "Đây là ảnh", attachment_id=owned)
        with patch.object(task_intents, "extract", return_value=Intent(action="clarify")) as model:
            self.agent.handle(ChatRequest(question="Đăng ký học phần", session_id=self.session, request_id=uuid4()))
        self.assertEqual(model.call_args.args[3], "IT1110 123456")

    def test_expired_remembered_file_is_forgotten_not_blocking(self):
        owned = uuid4()
        chat_store.put_attachment(str(self.session), str(owned), "IT1110 123456")
        self.ask({"action": "clarify"}, "Đây là ảnh", attachment_id=owned)
        self.assertEqual(chat_store.get_state(str(self.session))["attachment_id"], str(owned))
        with patch.object(chat_store, "attachment_text", return_value=None):  # an hour later the file is gone
            result = self.ask({"action": "clarify"}, "Thêm lịch họp nhóm")
        self.assertNotIn("hết hạn", result.answer)
        self.assertNotIn("attachment_id", chat_store.get_state(str(self.session)))

    def test_advisory_turn_releases_the_remembered_file(self):
        owned = uuid4()
        chat_store.put_attachment(str(self.session), str(owned), "Bảng điểm")
        self.assertIsNone(self.ask({"action": "advisory"}, "Tệp này nói gì về học bổng?", attachment_id=owned))
        self.assertNotIn("attachment_id", chat_store.get_state(str(self.session)))  # the keyword gate can skip the model again

    def test_auth_credentials_are_not_accepted_by_chat(self):
        state = chat_store.get_state(str(self.session))
        state["pending"] = {"intent": {"action": "course_register"}}
        chat_store.put_state(str(self.session), state)
        app = FastAPI(); app.include_router(router)
        with TestClient(app) as client, patch.object(task_intents, "extract") as model:
            response = client.post("/v1/chat/hust/auth", json={"session_id": str(self.session), "portal": "course_register", "username": "student", "password": "secret-for-test"})
        self.assertEqual(response.status_code, 404)
        self.assertNotIn("secret-for-test", response.text)
        self.assertNotIn("secret-for-test", json.dumps(chat_store.get_state(str(self.session))))
        model.assert_not_called()

    def test_continue_does_not_replace_explicit_schedule_confirmation(self):
        self.connected()
        with patch.object(google_calendar, "publish_chat_events") as publish:
            plan = self.ask({"action": "calendar_add", "events": [self.event]})
            result = self.ask({"action": "resume"}, "Tiếp tục")
        self.assertEqual(plan.task_status, "awaiting_confirmation")
        self.assertEqual(result.task_status, "awaiting_confirmation")
        self.assertIn("| Nội dung |", result.answer)
        publish.assert_not_called()

    def typed(self, intent, text):
        """A typed message with no draft_id."""
        request = ChatRequest(question=text, session_id=self.session, request_id=uuid4())
        with patch.object(task_intents, "extract", return_value=Intent.model_validate(intent)):
            return self.agent.handle(request)

    def test_clarify_without_words_asks_about_the_topic_or_neutrally(self):  # review 2026-12-02 f
        result = self.typed({"action": "clarify"}, "vậy có được không")
        self.assertEqual(result.task_status, "needs_information")
        self.assertNotIn("lịch", result.answer)
        self.assertNotIn("đăng ký", result.answer)
        result = self.typed({"action": "clarify", "registrations": [{"class_code": "742001"}]}, "742001 thì sao")
        self.assertIn("mã lớp", result.answer)

    def test_user_facts_are_indexed_only_after_confirmation(self):
        intent = {"action": "index_document", "facts": [{"code": "IT1110", "credits": 3, "prerequisites": [], "passed": True}]}
        self.ask(intent, "Ghi nhận IT1110 3 tín chỉ, không tiên quyết, đã đạt")
        self.assertIsNone(private_graph.node("course:IT1110"))
        self.ask({"action": "confirm"}, "Chốt")
        stored = private_graph.node("course:IT1110")
        self.assertEqual(stored["source"], "user-confirmed")
        self.assertTrue(stored["data"]["passed"])

    def test_credit_limit_without_semester_asks_for_missing_context(self):
        result = self.ask({"action": "index_document", "credit_limit": 24}, "Ghi nhận giới hạn tín chỉ 24")
        self.assertEqual(result.task_status, "needs_information")
        self.assertIn("học kỳ", result.answer)

    def test_failed_academic_prerequisite_is_reported(self):
        with patch.object(course_checks, "academic_check", return_value={"missing": [], "failures": ["IT1110: chưa đạt MI1110"]}):
            result = self.ask({"action": "course_register", "registrations": [{"course_code": "IT1110"}]}, "Đăng ký học phần IT1110")
        self.assertIn("chưa đạt MI1110", result.answer)

    def test_conflict_blocks_google_write(self):
        self.connected()
        private_graph.index_event({**self.event, "id": str(uuid4()), "title": "Học trên lớp"}, "user-confirmed")
        with patch.object(google_calendar, "publish_chat_events") as publish:
            result = self.ask({"action": "calendar_add", "events": [self.event]})
        self.assertIn("Học trên lớp", result.answer)
        self.assertEqual(result.task_status, "needs_information")
        publish.assert_not_called()

    def test_model_cannot_invent_registration_codes(self):
        result = self.ask({"action": "course_register", "registrations": [{"course_code": "IT9999"}]}, "Đăng ký học phần môn tin học")
        self.assertEqual(result.task_status, "needs_information")
        self.assertIn("mã học phần", result.answer)
        self.assertNotIn("IT9999", result.answer)

    def test_cancel_previews_and_keeps_local_data(self):
        private_graph.index_event({**self.event, "id": str(uuid4()), "class_code": "123456", "semester": "20261"}, "portal-confirmed")
        result = self.ask({"action": "class_register", "registration_operation": "cancel", "registrations": [{"class_code": "123456"}]}, "Hủy lớp 123456")
        self.assertEqual(result.task_status, "awaiting_confirmation")
        self.assertIn("Các lớp sẽ hủy", result.answer)
        self.assertEqual(len(private_graph.schedule()), 1)

if __name__ == "__main__":
    unittest.main()
