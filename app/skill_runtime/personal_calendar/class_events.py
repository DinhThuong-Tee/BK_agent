"""Calendar entries of classes just cancelled on QLĐT: find them, preview their removal, remove after 'chốt'.
Mixed into TaskAgent through CalendarTaskMixin; the registration skill calls class_removal_draft after its receipt.
"""
from __future__ import annotations

from fastapi import HTTPException

from app import chat_store
from app.core.codes import normalize_code
from app.core.tasks.helpers import reply
from app.skill_runtime.connections import google_calendar
from app.skill_runtime.personal_calendar import calendar_store
from mcp_servers.services.study_profile import private_graph

# What a cancelled class's calendar entry keeps in its removal draft: enough to show it and to check it again.
CLASS_EVENT_KEYS = ('id', 'title', 'day', 'end_day', 'start', 'end', 'recurrence', 'excluded_starts', 'room',
                    'reminder_minutes', 'notes', 'class_code', 'course_code', 'semester', 'google_copy', 'google_etag')


def _code(value):
    try:
        return normalize_code(str(value)) if value else None
    except ValueError:
        return None


class ClassEventsMixin:
    @staticmethod
    def class_calendar_events(codes, term=None):
        """Calendar entries the app made for these classes: events saved on this computer (``origin`` 'local', with their
        Google copy when they have one) and events saved only on Google ('google'). An entry naming another term
        is left alone."""
        wanted = {_code(code) for code in codes} - {None}

        def ours(event):
            if _code(event.get('class_code')) not in wanted:
                return False
            return not (term and event.get('semester') and _code(event['semester']) != _code(term))

        def kept(event, origin):
            return {**{key: event[key] for key in CLASS_EVENT_KEYS if key in event}, 'origin': origin}

        found = [kept(event, calendar_store.LOCAL) for event in calendar_store.all_events() if event.get('id') and ours(event)]
        seen = {event['id'] for event in found}
        for event, source in private_graph.schedule_sources():
            if source == 'google-confirmed' and event.get('id') and event['id'] not in seen and ours(event):
                found.append(kept(event, 'google'))
                seen.add(event['id'])
        return found

    def class_removal_draft(self, codes, term=None):
        """(entries, preview) for the calendar entries of classes just cancelled on QLĐT, or None when there are none.
        Called by the registration skill after the portal's receipt; nothing is removed until 'chốt'."""
        events = self.class_calendar_events(codes, term)
        return (events, self.cancelled_class_preview(events)) if events else None

    def cancelled_class_preview(self, events):
        try:
            table = self.schedule_table(events)
        except (KeyError, TypeError, ValueError):
            table = '\n'.join('• ' + str(event.get('title') or event.get('id')) for event in events)
        on_google = any(event.get('origin') == 'google' or event.get('google_copy') for event in events)
        return ('Lớp đã hủy trên cổng trường vẫn còn lịch do ứng dụng tạo:\n' + table
                + '\nNhắn “chốt” để gỡ các lịch này và hủy nhắc tương ứng'
                + (' (cả bản trên Google Calendar; xóa trên Google không hoàn tác được từ ứng dụng)' if on_google else '')
                + ', hoặc “hủy” để giữ lại. Chưa gỡ lịch nào.')

    def remove_cancelled_classes(self, task, state, session):
        """The removal draft of a cancelled class: preview → 'chốt' → check again → remove → receipt.

        Google-only entries are resolved (the app's own mark is checked) before anything is written; a reminder is
        removed only while it is still saved with the title and class it had in the draft."""
        events = task['cancelled_class_events']
        if not task.get('confirmed'):
            task['awaiting_confirmation'] = True
            return reply(self.cancelled_class_preview(events), 'awaiting_confirmation', links=[])
        remote = [event for event in events if event.get('origin') == 'google']
        if remote and not google_calendar.TOKEN_FILE.is_file():
            return self.need_google()
        lines, note, failed_ids = [], '', set()
        if remote:
            try:
                if not task.get('delete_targets'):
                    task['delete_targets'] = google_calendar.resolve_private_events(remote)
                    chat_store.put_state(session, state)
                results = google_calendar.remove_calendar_events(task['delete_targets'])
            except google_calendar.GoogleUnreachable as exc:
                return reply(f"{exc.detail} Chưa gỡ lịch nào; nhắn “tiếp tục” khi có mạng.", 'unavailable')
            except HTTPException as exc:
                if exc.status_code == 401:
                    return self.need_google()
                raise
            targets = {target['id']: target for target in task['delete_targets']}
            for item in results:
                if item['status'] == 'deleted':
                    self.forget_google_event(targets.get(item['id'], {'id': item['id']}))
            lines += ['• ' + item['title'] + ' (Google Calendar)' for item in results if item['status'] == 'deleted']
            changed = [item['title'] for item in results if item['status'] == 'changed']
            if changed:
                note += f"\nChưa xóa trên Google vì vừa được sửa ở đó: {', '.join(changed)}; hãy tự xóa trên Google nếu vẫn muốn."
            failed_ids = {item['id'] for item in results if item['status'] == 'failed'}
        current = {event['id']: event for event in calendar_store.all_events()}
        local, moved = [], []
        for event in events:
            if event.get('origin') not in (calendar_store.LOCAL, 'telegram'):  # 'telegram': a draft made before 2026-12-19
                continue
            saved = current.get(event['id'])
            if saved and saved.get('title') == event.get('title') and _code(saved.get('class_code')) == _code(event.get('class_code')):
                local.append(saved)
            elif saved:
                moved.append(event.get('title') or event['id'])
        if local:
            calendar_store.remove_events([event['id'] for event in local])
            for event in local:
                private_graph.remove_event(event['id'])
            lines += ['• ' + event['title'] + ' (lịch trên máy)' for event in local]
            mirrored, retry = [event for event in local if event.get('google_copy')], []
            if mirrored:
                note += self.remove_from_google(mirrored, retry) + self.keep_google_retry(state, retry)
        if moved:
            note += f"\nKhông gỡ vì đã đổi sau khi lập bản nháp: {', '.join(moved)}."
        if failed_ids:
            # Reminders are done; only the Google events left behind stay in the draft for 'tiếp tục'.
            task['delete_targets'] = [target for target in task['delete_targets'] if target['id'] in failed_ids]
            task['cancelled_class_events'] = [event for event in remote if 'sr' + event['id'].replace('-', '') in failed_ids]
            chat_store.put_state(session, state)
            failed = [target['title'] for target in task['delete_targets']]
            return reply('Đã gỡ một phần lịch của lớp đã hủy:\n' + '\n'.join(lines)
                         + f"\nChưa xóa được trên Google Calendar: {', '.join(failed)}. Nhắn “tiếp tục” để thử lại." + note,
                         'partial', links=[])
        state['pending'] = None
        if not lines:
            return reply('Không còn lịch nào của lớp đã hủy cần gỡ.' + note, 'done', links=[])
        return reply('Đã gỡ lịch của lớp đã hủy:\n' + '\n'.join(lines) + note, 'done', links=[])
