"""Calendar mixin: drafts, reads, edits and deletes of personal reminders; self supplies default_calendar_provider.

Google copies are in google_mirror.py, cancelled-class entries in class_events.py and the per-turn hooks (the channel
of a new reminder, «vẫn tạo», «chỉ buổi này», missed reminders) in calendar_turns.py; CalendarTaskMixin brings them
into TaskAgent.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, time
from uuid import UUID, uuid4

from fastapi import HTTPException

from app import chat_store
from app.skill_runtime.connections import google_calendar
from app.skill_runtime.personal_calendar import telegram_calendar, telegram_routes
from mcp_servers.services.study_profile import private_graph
from mcp_servers.services.study_profile import schedule_times
from app.core.tasks import calendar_rules
from app.core.tasks.intent_schema import Intent
from app.core.clock import LOCAL_TZ
from app.core.timeutil import rrule_parts, rrule_until
from app.core.tasks.helpers import (WEEKDAY_LABELS, event_description, hours_text, now_local, prepare_events,
                                   recurrence_text, reply, schedule_table)
from app.skill_runtime.personal_calendar import calendar_preview
from app.skill_runtime.personal_calendar.calendar_turns import (ALLOW_CONFLICT_TURN, ALSO_GOOGLE_TURN,
                                                             ONE_OCCURRENCE_TURN, CalendarTurnsMixin)
from app.skill_runtime.personal_calendar.class_events import ClassEventsMixin
from app.skill_runtime.personal_calendar.google_mirror import GOOGLE_OFF, GOOGLE_OFF_NOTE, GoogleMirrorMixin

# Listed items that are not Telegram reminders carry their origin in the listing.
SOURCE_LABELS = {"study_profile": " · hồ sơ học tập", "google": " · đã đồng bộ Google"}
# skill_specs 7.3 E2: an edit or delete that finds nothing offers the week's listing.
NOT_FOUND_HINT = "\nBạn có muốn xem lịch tuần này không? Nhắn “xem lịch tuần này”."
# «/tkb sửa theo file» (timetable_lookup/task_refresh.py): a calendar_update with this query is the refresh of
# the classes' reminders from the timetable file, drafted by that skill's ``refresh_classes_from_file``.
CLASS_REFRESH = "class_refresh_from_timetable"
# «/tkb qldt cập nhật»: the same refresh, from the student's own timetable read on QLĐT (timetable_lookup/portal_timetable.py).
CLASS_REFRESH_QLDT = "class_refresh_from_qldt"
UNREADABLE = (schedule_times.ScheduleDataMissing, KeyError, TypeError, ValueError, OverflowError)


class CalendarTaskMixin(CalendarTurnsMixin, ClassEventsMixin, GoogleMirrorMixin):
    @staticmethod
    def schedule_table(events):
        return schedule_table(events)

    def preview_table(self, events):
        existing = private_graph.schedule()
        rows, hidden = calendar_preview.preview_rows(existing, events)
        note = f"\n(Đã ẩn {hidden} lịch khác không cùng ngày với lịch mới.)" if hidden else ""
        return self.schedule_table(rows) + note


    @staticmethod
    def overlap_gate(task, conflicts, heading='Lịch bị trùng:'):
        """(reply that stops the draft, note for the preview). An overlap stops a reminder unless the student said to
        create it anyway ('vẫn tạo', before_intent → task['allow_conflicts']); then the preview names the overlap."""
        if not conflicts:
            return None, ''
        lines = '\n'.join(f"• {item['event']} trùng {item['other']}; {item['suggestion']}" for item in conflicts)
        if task.get('allow_conflicts'):
            return None, '\nTrùng giờ, vẫn tạo theo yêu cầu của bạn:\n' + lines
        task['confirmed'] = False
        return reply(heading + '\n' + lines + '\nĐổi giờ rồi gửi lại, hoặc nhắn “vẫn tạo” để tạo dù trùng; chưa lưu lịch nào.',
                     'needs_information'), ''

    def calendar(self, intent, state, session):
        task = state["pending"]
        if state.pop(ALLOW_CONFLICT_TURN, False):
            task['allow_conflicts'] = True
        provider = intent.calendar_provider or self.default_calendar_provider
        refresh = getattr(self, 'refresh_classes_from_file', None)
        if intent.action == 'calendar_update' and refresh and (task.get('class_refresh') is not None
                                                                or intent.query in (CLASS_REFRESH, CLASS_REFRESH_QLDT)):
            if intent.query == CLASS_REFRESH_QLDT:
                task.setdefault('class_refresh_source', 'qldt')
            return refresh(task, state, session)
        if intent.action == 'calendar_update' and (provider != 'telegram' or any(event.event_kind == 'class' for event in intent.events)):
            return reply('Hiện chỉ hỗ trợ sửa lịch cá nhân trên máy để nhắc qua Telegram. Chưa sửa lịch Google hoặc lịch lớp học.', 'needs_information')
        # A study/class reminder does not imply Google Calendar. Respect the
        # requested provider; Telegram is also valid for school schedules.
        if intent.action == "calendar_delete" and task.get("cancelled_class_events"):
            # Drafted by the registration skill after a class was cancelled on QLĐT (class_removal_draft).
            return self.remove_cancelled_classes(task, state, session)
        if provider == 'telegram':
            return self.telegram_calendar(intent, state, session)
        if intent.action == "calendar_add":
            events, missing = prepare_events(intent, task["id"], now_local(), reject_past=True, require_repeat_until=True)
            if missing:
                return reply("Mình cần bạn bổ sung trước khi tạo lịch:\n" + "\n".join(missing), "needs_information")
            # Persist the resolved time and stable IDs before the first external write.
            if not task.get("prepared"):
                task["prepared"] = events
                chat_store.put_state(session, state)
            events = task["prepared"]
            check = private_graph.check_schedule_conflicts(events)
            if check['missing']:
                return reply('Chưa đủ dữ liệu để kiểm tra trùng lịch: ' + '; '.join(check['missing']), 'needs_information')
            blocked, overlap = self.overlap_gate(task, check['conflicts'])
            if blocked:
                return blocked
            if not task.get("confirmed"):
                task["awaiting_confirmation"] = True
                warnings = ('\nCảnh báo deadline cùng thời điểm: ' + ', '.join(item['other'] for item in check['warnings'])
                            if check['warnings'] else '') + schedule_times.unreadable_note(check) + overlap
                return reply(
                    "Bảng lịch tổng hợp học tập & cá nhân (giờ Việt Nam):\n" + self.preview_table(events) + calendar_preview.series_counts(events) + warnings + "\nNhắn 'chốt lịch' để kiểm tra lịch Google hiện tại và đồng bộ các mục mới, hoặc gửi chỉnh sửa.", "awaiting_confirmation", links=[])
        if not google_calendar.TOKEN_FILE.is_file():
            return self.need_google(offer_telegram=intent.action == 'calendar_add')
        try:
            if intent.action == "calendar_add":
                earliest = min(datetime.fromisoformat(event["day"] + "T00:00:00").replace(tzinfo=LOCAL_TZ) for event in events)
                # From the end day: an event past midnight must see next morning's Google events (skills review #24).
                latest = max(datetime.fromisoformat(event.get("end_day", event["day"]) + "T00:00:00").replace(tzinfo=LOCAL_TZ)
                             + timedelta(days=366 if event.get("recurrence") else 1) for event in events)
                remote = google_calendar.read_calendar(earliest, latest)
                check = private_graph.check_schedule_conflicts(events, remote)
                if check['missing']:
                    return reply('Chưa đủ dữ liệu để kiểm tra trùng lịch: ' + '; '.join(check['missing']), 'needs_information')
                blocked, _ = self.overlap_gate(task, check['conflicts'], 'Lịch Google hiện tại có xung đột:')
                if blocked:
                    return blocked
                completed = set(task.get("completed", []))
                remaining = [event for event in events if event["id"] not in completed]
                results = google_calendar.publish_chat_events(remaining)
                completed.update(item["id"] for item in results if item["status"] not in {"failed", "unauthorized"})
                # "changed": edited on Google meanwhile and left as the student made it; not retried, not mirrored.
                changed = {item["id"] for item in results if item["status"] == "changed"}
                task["changed"] = sorted(set(task.get("changed", [])) | changed)
                for event in events:
                    if event["id"] in completed and event["id"] not in task["changed"]:
                        private_graph.index_event(event)
                task["completed"] = list(completed)
                chat_store.put_state(session, state)
                if any(item["status"] == "unauthorized" for item in results):
                    # The draft stays: after signing in again, 'tiếp tục' sends only what is left (#73).
                    task["confirmed"] = True
                    answer = self.need_google(offer_telegram=intent.action == 'calendar_add')
                    answer.answer = f"Đã tạo/cập nhật {len(completed)}/{len(events)} lịch Google; phiên Google đã hết hiệu lực. " + answer.answer
                    return answer
                failures = [item["title"] for item in results if item["status"] == "failed"]
                if failures:
                    return reply(f"Đã tạo/cập nhật {len(completed)}/{len(events)} lịch Google. Chưa gửi được: {', '.join(failures)}. Nhắn 'tiếp tục' để thử lại phần chưa xong.", "partial")
                state["pending"] = None
                kept = set(task.get("changed", []))
                lines = [f"• {event['title']}: {event['day']} " + (event['start'][:5] + " (thời lượng mặc định 30 phút)" if event.get('end_defaulted') else hours_text(event)) + f", nhắc trước {event['reminder_minutes']} phút" + ("; lặp " + recurrence_text(event["recurrence"][0]) if event.get("recurrence") else "") for event in events if event["id"] not in kept]
                note = ("\nKhông ghi đè vì vừa được sửa trên Google: " + ", ".join(event["title"] for event in events if event["id"] in kept)
                        + ". Lịch đó giữ nguyên như bạn đã sửa." if kept else "")
                return reply("Đã thêm lịch vào Google Calendar (giờ Việt Nam):\n" + "\n".join(lines)
                             + calendar_preview.series_counts([event for event in events if event["id"] not in kept]) + note, links=[])
            now = now_local()
            start = datetime.combine(intent.from_day or now.date(), time.min, LOCAL_TZ)
            end = datetime.combine(intent.to_day + timedelta(days=1), time.min, LOCAL_TZ) if intent.to_day else start + timedelta(days=7)
            if end <= start or end - start > timedelta(days=366):
                return reply("Hãy chọn khoảng ngày hợp lệ, tối đa một năm.", "needs_information")
            if intent.action == "calendar_delete" and task.get("delete_targets"):
                matches = task["delete_targets"]
            elif intent.action == "calendar_delete" and intent.target_index:
                listed = state.get("listed", [])
                if intent.target_index > len(listed):
                    return reply("Số thứ tự không có trong danh sách lịch vừa đọc. Hãy yêu cầu đọc lịch hoặc chỉ rõ tên và ngày.", "needs_information")
                matches = [listed[intent.target_index - 1]]
                if matches[0].get('calendar_provider'):
                    # A number from the local listing (Telegram reminders, study profile): not a Google event ID.
                    return reply('Danh sách vừa đọc là lịch cá nhân trên máy, không phải lịch Google. Hãy nhắn “đọc lịch Google” '
                                 'trước khi chọn số để xóa; chưa xóa lịch nào.', 'needs_information')
            else:
                matches = google_calendar.read_calendar(start, end, intent.query)
            if intent.action == "calendar_list":
                state["listed"] = matches
                state["pending"] = None
                # A whole range read without a filter shows every event the app made there: a saved copy whose
                # event is gone was deleted in Google's own app, and would otherwise block that time forever (#27).
                gone = [] if intent.query else self.forget_deleted_google_copies(matches, start, end)
                note = ("\n\nĐã gỡ bản sao trên máy của lịch đã xóa trên Google: " + ", ".join(gone) + ".") if gone else ""
                # Provider I/O, including possible OAuth token refresh, happened above.
                if not matches:
                    return reply(
                        f"Không có lịch phù hợp trên Google Calendar từ {start.date()} đến {(end - timedelta(days=1)).date()}." + note, links=[])
                return reply(
                    f"Lịch Google từ {start.date()} đến {(end - timedelta(days=1)).date()}:\n" + "\n".join(f"{index}. {event_description(event)}" for index, event in enumerate(matches, 1)) + note, links=[])
            if not task.get("delete_targets") and not intent.query and not intent.target_index and not (intent.all_matches and intent.from_day and intent.to_day):
                return reply("Bạn muốn xóa lịch nào? Cho mình tên kèm ngày, hoặc số thứ tự trong danh sách vừa đọc.", "needs_information")
            if not matches:
                state["pending"] = None
                return reply("Không tìm thấy lịch phù hợp để xóa. Chưa xóa sự kiện nào." + NOT_FOUND_HINT.replace('xem lịch', 'đọc lịch Google'))
            if len(matches) > 1 and not intent.all_matches and not task.get("delete_targets"):
                state["listed"] = matches
                return reply("Có nhiều lịch phù hợp. Bạn muốn xóa số nào?\n" + "\n".join(f"{index}. {event_description(event)}" for index, event in enumerate(matches, 1)), "needs_information", links=[])
            # Snapshot actual remote IDs before delete. Replays cannot broaden the target set.
            if not task.get("delete_targets"):
                task["delete_targets"] = matches
                chat_store.put_state(session, state)
            # Draft → confirm, as for the Telegram calendar: nothing is deleted until the student confirms
            # the exact snapshot above (a cancelled class's entries have their own draft: remove_cancelled_classes).
            if not task.get("confirmed"):
                task["awaiting_confirmation"] = True
                return reply("Sẽ xóa các lịch sau khỏi Google Calendar:\n" +
                             "\n".join(f"{index}. {event_description(event)}" for index, event in enumerate(task["delete_targets"], 1)) +
                             f"\nTổng cộng {len(task['delete_targets'])} mục. Xóa trên Google không hoàn tác được từ ứng dụng." +
                             "\nNhắn 'chốt' để xác nhận xóa, hoặc 'hủy' để giữ lịch.", "awaiting_confirmation", links=[])
            results = google_calendar.remove_calendar_events(task["delete_targets"])
            targets = {event["id"]: event for event in task["delete_targets"]}
            for item in results:
                if item["status"] == "deleted":
                    self.forget_google_event(targets.get(item["id"], {"id": item["id"]}))
            # Each result with its date and time, as in the draft: twenty «Đi làm» say nothing about which were deleted.
            def described(item):
                return event_description(targets[item["id"]]) if item["id"] in targets else item["title"]
            failed = [described(item) for item in results if item["status"] == "failed"]
            # 412: edited on Google after it was read; the same snapshot can never be deleted, so it is not retried.
            changed = [described(item) for item in results if item["status"] == "changed"]
            changed_note = ("\nLịch đã thay đổi trên Google sau khi bạn xem nên chưa xóa: " + ", ".join(changed)
                            + ". Hãy đọc lại lịch rồi yêu cầu xóa lại nếu vẫn muốn.") if changed else ""
            deleted = [described(item) for item in results if item["status"] == "deleted"]
            if failed:
                failed_ids = {item["id"] for item in results if item["status"] == "failed"}
                task["delete_targets"] = [event for event in task["delete_targets"] if event["id"] in failed_ids]
                return reply("Đã xử lý yêu cầu xóa, nhưng chưa xóa được: " + ", ".join(failed) + ". Nhắn 'tiếp tục' để kiểm tra lại." + changed_note, "partial")
            state["pending"] = None
            state["listed"] = []
            if not deleted:
                return reply(changed_note.strip(), "needs_information")
            return reply("Đã xóa khỏi Google Calendar:\n" + "\n".join("• " + title for title in deleted) + changed_note,
                         "partial" if changed else "done")
        except google_calendar.GoogleUnreachable as exc:
            # Raised by the session refresh or the read phase, before any Google write: nothing changed, the draft
            # (and its confirmation) stays for "tiếp tục".
            return reply(f"{exc.detail} Công việc của bạn vẫn được giữ; nhắn “tiếp tục” khi có mạng.", "unavailable")
        except HTTPException as exc:
            if exc.status_code == 401:
                return self.need_google(offer_telegram=intent.action == 'calendar_add')
            raise

    def google_connect(self, intent, state, session):
        return self.need_google()

    def telegram_pair(self, intent, state, session):
        if not state.get('awaiting_telegram_id') or not intent.telegram_user_id:
            return reply('Hãy nhắn “kết nối Telegram” để bắt đầu kết nối người nhận.', 'needs_information')
        try:
            result = telegram_routes.pair_user(intent.telegram_user_id)
        except HTTPException as exc:
            return reply(str(exc.detail) + '\nBấm Kết nối Telegram để lấy liên kết Start của BK copilot (@bk_copilot_bot).', 'needs_information', [{'type': 'connect_telegram'}])
        if not result['connected']:
            return reply(result['message'], 'needs_information', [{'type': 'connect_telegram'}])
        state.pop('awaiting_telegram_id', None)
        if state.pop('calendar_saved_waiting_telegram', False):
            return reply('Đã kết nối Telegram. Lịch của bạn đã được lưu trước đó và không cần tạo lại.')
        if state.get('pending') and state['pending'].get('confirmed') and state['pending']['intent']['action'] in {'calendar_add', 'calendar_update'}:
            return self.calendar(Intent.model_validate(state['pending']['intent']), state, session)
        return reply('Đã lưu Telegram User ID và kết nối BK copilot (@bk_copilot_bot). Các lần sau sẽ dùng ID đã lưu để nhắc lịch.')

    def calendar_list(self, intent, state, session):
        # Reading another calendar must not replace a pending registration or draft.
        previous = state.get('pending')
        state['pending'] = {'id': str(uuid4()), 'intent': intent.model_dump(mode='json')}
        try:
            return self.calendar(intent, state, session)
        finally:
            state['pending'] = previous

    def telegram_onboarding(self, saved=False):
        intro = 'Đã lưu lịch cá nhân trên máy. Chưa thể gửi nhắc vì đây là lần đầu kết nối Telegram.\n' if saved else ''
        return reply(intro + 'Mở BK copilot — @bk_copilot_bot:\n1. Bấm Kết nối Telegram để lấy liên kết mở bot, rồi bấm Start trong Telegram.\n2. Cung cấp Telegram User ID của bạn; có thể nhắn “ID: 123456789” ngay trong chat hoặc nhập vào hộp kết nối.\nNếu chưa biết ID, bấm “Lấy ID” sau khi Start. Chỉ cần kết nối một lần, ID sẽ được lưu cho các lần sau.', 'setup_required', [{'type': 'connect_telegram'}])

    @staticmethod
    def not_telegram_item(item, index):
        source = item.get('calendar_provider')
        if source == 'study_profile':
            return reply(f'Mục số {index} thuộc thời khóa biểu trong hồ sơ học tập, không phải lịch nhắc Telegram; chưa thay đổi gì.', 'needs_information')
        if source == 'google':
            return reply(f'Mục số {index} là lịch đã đồng bộ Google; hãy đọc và thay đổi qua lịch Google.', 'needs_information')
        return reply('Danh sách vừa đọc thuộc Google. Hãy nhắn “đọc lịch Telegram” trước khi chọn số.', 'needs_information')


    def profile_occurrences(self, begin, finish, query=''):
        """Saved timetable/Google entries of the private graph that are not Telegram reminders."""
        telegram_ids = {event['id'] for event in telegram_calendar.all_events()}
        result = []
        for event, source in private_graph.schedule_sources():
            if event.get('calendar_provider') == 'telegram' or event.get('id') in telegram_ids:
                continue
            if query.casefold() not in str(event.get('title', '')).casefold():
                continue
            try:
                times = schedule_times.occurrences(event, begin, finish)
            except UNREADABLE:
                continue
            provider = 'google' if source == 'google-confirmed' else 'study_profile'
            result.extend({"id": event['id'] + '@' + start.isoformat(), "local_id": event['id'], "title": event['title'],
                           "start": {"dateTime": start.isoformat()}, "end": {"dateTime": end.isoformat()},
                           "calendar_provider": provider} for start, end in times)
        return result

    def resolve_listed_update(self, intent, state, task):
        """Turn 'sửa lịch số N …' into an update of that stored Telegram event, keeping unchanged fields."""
        listed = state.get('listed', [])
        if intent.target_index > len(listed):
            return None, reply('Số thứ tự không có trong danh sách vừa đọc. Hãy đọc lịch cá nhân trước.', 'needs_information')
        item = listed[intent.target_index - 1]
        if item.get('calendar_provider') != 'telegram':
            return None, self.not_telegram_item(item, intent.target_index)
        stored = next((event for event in telegram_calendar.all_events() if event['id'] == item.get('local_id')), None)
        if not stored:
            return None, reply('Lịch cần sửa đã bị xóa. Hãy đọc lại lịch trước khi thay đổi; chưa sửa lịch nào.', 'needs_information')
        if stored.get('end_day') and stored['end_day'] != stored['day']:
            return None, reply('Lịch kéo dài qua nửa đêm chưa sửa được theo số thứ tự. Hãy xóa rồi tạo lại lịch này.', 'needs_information')
        if len(intent.events) > 1:
            return None, reply('Mỗi lần chỉ sửa một lịch. Hãy nêu thay đổi cho lịch số ' + str(intent.target_index) + '.', 'needs_information')
        one = bool(stored.get('recurrence')) and state.pop(ONE_OCCURRENCE_TURN, False)
        try:
            base = calendar_rules.stored_event_draft(stored)
            if one:
                # "…, chỉ buổi này": that occurrence becomes a single event; the series skips it (telegram_calendar).
                occurrence = datetime.fromisoformat(item['start']['dateTime']).astimezone(LOCAL_TZ)
                base = base.model_copy(update={'weekdays': [], 'repeat_until': None, 'day': occurrence.date()})
                task['one_occurrence'] = occurrence.isoformat()
            merged = calendar_rules.merge_event_change(base, intent.events[0] if intent.events else None)
            target = UUID(stored['id'])
        except (KeyError, TypeError, ValueError):
            return None, reply('Lịch đã lưu có dữ liệu không đọc được; hãy xóa rồi tạo lại.', 'needs_information')
        resolved = intent.model_copy(update={'events': [merged], 'target_event_id': target, 'target_index': None})
        task['intent'] = resolved.model_dump(mode='json')
        task['update_target'] = stored['id']
        if stored.get('recurrence') and not one:
            # The request as asked, so “chỉ buổi này” (a button under the preview) can redo it for that occurrence.
            task['listed_change'] = {'index': intent.target_index,
                                     'events': [event.model_dump(mode='json', exclude_unset=True) for event in intent.events]}
        return resolved, None

    def telegram_calendar(self, intent, state, session):
        task = state['pending']
        if intent.action == 'calendar_update' and intent.target_index:
            intent, problem = self.resolve_listed_update(intent, state, task)
            if problem:
                return problem
        if intent.action in {'calendar_add', 'calendar_update'}:
            updating = intent.action == 'calendar_update'
            if 'also_google' not in task:  # decided on the turn that made the draft, kept for its follow-ups
                choice = state.pop(ALSO_GOOGLE_TURN, False)
                task['also_google'] = not updating and choice is True
                if not updating and choice == GOOGLE_OFF:
                    task['google_off'] = True
            target = str(intent.target_event_id) if intent.target_event_id else None
            existing_target = next((event for event in telegram_calendar.all_events() if event['id'] == target), None) if updating else None
            allowed = {state.get('last_calendar_event_id'), task.get('update_target')} - {None}
            if updating and (not existing_target or target not in allowed or len(intent.events) != 1):
                return reply('Không còn xác định được lịch vừa tạo để sửa. Hãy đọc lại lịch và nêu rõ lịch cần thay đổi; chưa tạo hoặc sửa lịch nào.' + NOT_FOUND_HINT, 'needs_information')
            # A new weekly series needs an end date; moving an existing one keeps the end it already has.
            events, missing = prepare_events(intent, task['id'], now_local(), reject_past=True, require_repeat_until=not updating)
            if missing:
                return reply('Mình cần bạn bổ sung trước khi tạo lịch:\n' + '\n'.join(missing), 'needs_information')
            one = task.get('one_occurrence') if updating else None
            if one and not task.get('prepared'):
                # The edited occurrence is saved as its own event (new ID); the series skips that date.
                series = {**existing_target, 'excluded_starts': sorted(set(existing_target.get('excluded_starts', [])) | {one})}
                events = [series, events[0]]
            elif updating:
                events[0]['id'] = target
                if existing_target.get('excluded_starts'):
                    # Skipped dates stay skipped even when the series moves to another hour.
                    new_start = time.fromisoformat(events[0]['start'])
                    events[0]['excluded_starts'] = sorted({
                        datetime.combine(datetime.fromisoformat(value).date(), new_start, LOCAL_TZ).isoformat()
                        for value in existing_target['excluded_starts']})
            # google_copy: this reminder is mirrored on Google Calendar, so its edits and deletes are mirrored too.
            if (existing_target.get('google_copy') if updating else task.get('also_google')):
                for event in events:
                    event['google_copy'] = True
                    if updating and event['id'] == target and existing_target.get('google_etag'):
                        event['google_etag'] = existing_target['google_etag']  # an edit made on Google is seen
            if not task.get('prepared'):
                task['prepared'] = events
            events = task['prepared']
            self.google_since_draft(task, events)
            check = private_graph.check_schedule_conflicts(events)
            if check['missing']:
                return reply('Chưa đủ dữ liệu để kiểm tra trùng lịch: ' + '; '.join(check['missing']), 'needs_information')
            blocked, overlap = self.overlap_gate(task, check['conflicts'])
            if blocked:
                return blocked
            if not task.get('confirmed'):
                task['awaiting_confirmation'] = True
                warnings = ('\nCảnh báo deadline cùng thời điểm: ' + ', '.join(item['other'] for item in check['warnings'])
                            if check['warnings'] else '') + schedule_times.unreadable_note(check) + overlap
                mirrored = any(event.get('google_copy') for event in events)
                channels = ('nhắc qua Telegram và ' + ('cập nhật cả bản trên' if updating else 'thêm vào') + ' Google Calendar'
                            if mirrored else 'nhắc qua Telegram')
                if task.get('google_off'):
                    warnings += GOOGLE_OFF_NOTE
                changes = ('\n' + calendar_preview.change_lines(existing_target, events[-1], one, listed='listed_change' in task)) if updating else ''
                shown = events[1:] if one else events
                return reply(
                    'Bảng lịch tổng hợp (giờ Việt Nam):\n' + self.preview_table(shown) + calendar_preview.series_counts(shown) + changes + warnings + f"\nNhắn 'chốt lịch' để lưu trên máy và {channels}, hoặc gửi chỉnh sửa.", 'awaiting_confirmation', links=[])
            try:
                if one:
                    for event in events:  # both are checked before either is written
                        private_graph.ensure_indexable({**event, 'calendar_provider': 'telegram'})
                    telegram_calendar.save_events(events[:1], update=True)  # the series, now skipping that date
                    telegram_calendar.save_events(events[1:])
                else:
                    telegram_calendar.save_events(events, update=updating)
            except private_graph.FactConflict as exc:  # checked before saving: nothing was written
                task['confirmed'] = False
                return reply(f"{exc} Chưa lưu lịch nào.", 'needs_information')
            task['saved'] = True
            google_note = ''
            if any(event.get('google_copy') for event in events):
                retry, overwrite = [], []
                google_note = (self.copy_to_google(events, updating, retry, overwrite) + self.keep_google_retry(state, retry)
                               + self.keep_google_overwrite(state, overwrite))
            if len(events) == 1:
                state['last_calendar_intent'] = intent.model_dump(mode='json')
                state['last_calendar_event_id'] = events[0]['id']
            else:
                state.pop('last_calendar_intent', None)
                state.pop('last_calendar_event_id', None)
            if not telegram_calendar.is_connected():
                state['awaiting_telegram_id'] = True
                # The event is already saved: keep setup state, not an executable draft.
                state['calendar_saved_waiting_telegram'] = True
                state['pending'] = None
                onboarding = self.telegram_onboarding(saved=True)
                if google_note:
                    onboarding.answer = google_note.strip() + '\n' + onboarding.answer
                return onboarding
            state.pop('awaiting_telegram_id', None)
            state['pending'] = None
            heading = 'Đã cập nhật lịch cá nhân và thời gian nhắc Telegram' if updating else 'Đã lưu lịch cá nhân và lên lịch nhắc qua Telegram'
            if one:
                heading = f'Đã sửa riêng buổi {datetime.fromisoformat(one):%d/%m/%Y}; các buổi khác của chuỗi giữ nguyên'
            return reply(heading + ':\n' + self.schedule_table(events[1:] if one else events) + calendar_preview.series_counts(events[1:] if one else events) + '\nGiữ ứng dụng local chạy và máy có mạng để gửi nhắc đúng giờ.'
                         + google_note, links=[])
        now = now_local()
        begin = datetime.combine(intent.from_day or now.date(), time.min, LOCAL_TZ)
        finish = datetime.combine(intent.to_day + timedelta(days=1), time.min, LOCAL_TZ) if intent.to_day else begin + timedelta(days=7)
        if finish <= begin or finish - begin > timedelta(days=366):
            return reply('Hãy chọn khoảng ngày hợp lệ, tối đa một năm.', 'needs_information')
        if intent.action == 'calendar_delete' and task.get('confirmed'):
            matches = task.get('delete_targets') or []
            if not matches:
                return reply('Bản nháp xóa không còn danh sách lịch đã xem trước. Hãy đọc lại lịch trước khi xóa.', 'needs_information')
        elif intent.action == 'calendar_delete' and intent.target_index:
            listed = state.get('listed', [])
            if intent.target_index > len(listed):
                return reply('Số thứ tự không có trong danh sách vừa đọc. Hãy đọc lịch cá nhân trước.', 'needs_information')
            matches = [listed[intent.target_index - 1]]
            if matches[0].get('calendar_provider') != 'telegram':
                return self.not_telegram_item(matches[0], intent.target_index)
        else:
            matches = telegram_calendar.read_calendar(begin, finish, intent.query)
        if intent.action == 'calendar_list':
            profile = self.profile_occurrences(begin, finish, intent.query)
            matches = sorted([*matches, *profile], key=lambda item: item['start']['dateTime'])
            state['listed'] = matches
            state['pending'] = None
            if not matches:
                return reply(
                    f'Không có lịch cá nhân phù hợp từ {begin.date()} đến {(finish - timedelta(days=1)).date()}.')
            heading = ('Lịch của bạn (mục không ghi nguồn là lịch nhắc qua Telegram):' if profile
                       else 'Lịch cá nhân · nhắc qua Telegram:')
            return reply(
                heading + '\n' + '\n'.join(f'{index}. {event_description(event)}{SOURCE_LABELS.get(event.get("calendar_provider"), "")}'
                                           for index, event in enumerate(matches, 1)), links=[])
        if not intent.query and not intent.target_index and not (intent.all_matches and intent.from_day and intent.to_day):
            return reply('Bạn muốn xóa lịch nào? Cho mình tên kèm ngày, hoặc số trong danh sách vừa đọc.', 'needs_information')
        if not matches:
            if intent.action == 'calendar_delete' and not intent.target_index and google_calendar.has_session():
                # Nothing on this computer, but the event may be on Google only ("xóa lịch đi làm trên máy và gg
                # calendar", 2026-12-15): look there. It is still a draft: Google's own preview and 'chốt' follow.
                # Saved in the draft too: 'chốt' rebuilds the intent from it and must not take this local path.
                intent.calendar_provider = 'google'
                state['pending']['intent']['calendar_provider'] = 'google'
                chat_store.put_state(session, state)
                return self.calendar(intent, state, session)
            state['pending'] = None
            return reply('Không tìm thấy lịch cá nhân phù hợp để xóa.' + NOT_FOUND_HINT)
        series = intent.delete_series
        if series and not task.get('confirmed'):
            # One preview line (and one delete) per series, not per occurrence.
            first = {}
            for match in matches:
                first.setdefault(match['local_id'], match)
            matches = list(first.values())
        if len(matches) > 1 and not intent.all_matches:
            state['listed'] = matches
            return reply('Có nhiều lịch phù hợp. Bạn muốn xóa số nào?\n' + '\n'.join(f'{index}. {event_description(event)}' for index, event in enumerate(matches, 1)), 'needs_information', links=[])
        if not task.get('confirmed'):
            task['delete_targets'] = matches
            task['awaiting_confirmation'] = True
            lines = []
            for index, event in enumerate(matches, 1):
                start = datetime.fromisoformat(event['start']['dateTime']).astimezone(LOCAL_TZ)
                end = datetime.fromisoformat(event['end']['dateTime']).astimezone(LOCAL_TZ)
                reminder = event.get('reminder_minutes')
                notice = ('đúng giờ' if reminder == 0 else f'trước {reminder} phút') if reminder is not None else 'theo lịch đã lưu'
                if series and event.get('recurrence'):
                    lines.append(f"{index}. {event['title']}: cả chuỗi lặp {recurrence_text(event['recurrence'][0])}, {start:%H:%M}–{end:%H:%M}; hủy mọi lời nhắc còn lại")
                    continue
                scope = '; chỉ lần này' if event.get('recurrence') and len(matches) == 1 else ''
                lines.append(f"{index}. {event['title']}: {start:%d/%m/%Y %H:%M}–{end:%d/%m/%Y %H:%M}; nhắc {notice}{scope}")
            hint = ''
            if not series and any(event.get('recurrence') for event in matches):
                hint = "\nĐây là buổi của lịch lặp hàng tuần; chỉ các buổi trên bị xóa. Muốn xóa cả chuỗi, nhắn 'xóa cả chuỗi'."
            on_google = {event['id'] for event in telegram_calendar.all_events() if event.get('google_copy')}
            google_note = ('\nCác lịch này cũng có trên Google Calendar: ' + ('buổi bị xóa sẽ được bỏ' if not series and
                           all(event.get('recurrence') for event in matches) else 'bản trên Google sẽ bị xóa')
                           + ' theo; xóa trên Google không hoàn tác được từ ứng dụng.'
                           if any(match.get('local_id') in on_google for match in matches) else '')
            # The same name on Google that is not a copy of these: deleted in the same 'chốt'.
            extra, unread = ([], '') if intent.target_index else self.google_only_matches(begin, finish, intent.query, matches, series)
            task['google_targets'] = extra
            google_note += ('\nVà xóa trên Google Calendar (lịch chỉ có trên Google):\n{google}'
                            '\nXóa trên Google không hoàn tác được từ ứng dụng.' if extra else '') + unread
            # Titles from Google are not the student's: never clickable (links=[], #23).
            google_note = google_note.replace('{google}', '\n'.join(
                f"{index}. " + (f"{event['title']}: cả chuỗi lặp" if event.get('series') else event_description(event)) for index, event in enumerate(extra, 1)))
            return reply('Sẽ xóa các lịch cá nhân và hủy nhắc Telegram tương ứng (nguồn: lịch cá nhân):\n' + '\n'.join(lines) + hint + google_note
                         + "\nNhắn 'chốt' để xác nhận xóa, hoặc 'hủy' để giữ lịch.", 'awaiting_confirmation', links=[])
        local_ids = {match.get('local_id') for match in matches}
        mirrored = {event['id']: event for event in telegram_calendar.all_events()
                    if event['id'] in local_ids and event.get('google_copy')}
        try:
            results = telegram_calendar.delete_events(matches, series=series)
        except HTTPException as exc:
            if exc.status_code != 409:
                raise
            state['pending'] = None
            state['listed'] = []
            return reply(str(exc.detail), 'waiting')
        state['pending'] = None
        state['listed'] = []
        heading = 'Đã xóa cả chuỗi lịch lặp và hủy mọi nhắc Telegram tương ứng' if series else 'Đã xóa lịch cá nhân và hủy nhắc Telegram tương ứng'
        google_only = self.delete_google_only(task.get('google_targets') or [])
        # With the date and time of each, as in the draft. delete_events answers in the order of the matches: one per
        # occurrence, or one per event (its first match) when the whole series goes.
        if series:
            firsts = {}
            for match in matches:
                firsts.setdefault(match.get('local_id'), match)
            lines = [event_description(match) + ' (cả chuỗi lặp)' for match in firsts.values()]
        else:
            lines = [event_description(match) for match in matches]
        if len(lines) != len(results):
            lines = [item['title'] for item in results]
        return reply(heading + ':\n' + '\n'.join('• ' + line for line in lines) + self.mirror_delete(mirrored, state)
                     + google_only)
