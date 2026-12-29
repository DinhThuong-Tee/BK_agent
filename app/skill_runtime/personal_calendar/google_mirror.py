"""Google Calendar copies of the events saved on this computer, the only source of reminders: send, retry, overwrite after an edit on Google, delete, and
"đưa lịch cũ lên Google". Mixed into TaskAgent through CalendarTaskMixin; self supplies schedule_table and
series_counts. The local save always stands, whatever Google answers.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta

from fastapi import HTTPException

from app.core.clock import LOCAL_TZ
from app.core.oauth import clients as oauth_clients
from app.core.routing_text import fold
from app.core.tasks.helpers import event_description, now_local, reply
from app.skill_runtime.connections import google_calendar
from app.skill_runtime.personal_calendar import calendar_preview, calendar_store
from mcp_servers.services.study_profile import private_graph
from mcp_servers.services.study_profile import schedule_times

# Reminders whose Google copy is behind this machine ({id, title}); "tiếp tục" sends them again (resume_idle).
GOOGLE_RETRY = "calendar_google_retry"
# When the retry list last grew (iso). Older than RETRY_HOURS, "tiếp tục" no longer writes to Google from it: the
# student has moved on (skills review 2026-12-08). A list saved without it (older states) counts as fresh.
GOOGLE_RETRY_AT = "calendar_google_retry_at"
RETRY_HOURS = 24
# An agent run waiting for "tiếp tục": that word is the run's, not a Google retry's or offer's.
HELD_RUN = {'interrupted', 'paused_limit', 'needs_information'}
# Reminders edited on Google that the app did not overwrite ({id, title}); "ghi đè lên Google" writes them anyway.
# Kept as {'jobs': [...], 'at': iso}; the question expires like the mirror draft (OVERWRITE_MINUTES).
GOOGLE_OVERWRITE = "calendar_google_overwrite"
GOOGLE_OVERWRITE_NOW = "calendar_google_overwrite_now"
# "không ghi đè" / "đừng ghi đè": set by before_intent for this turn; resume_idle drops the question and says so.
GOOGLE_OVERWRITE_DECLINED = "calendar_google_overwrite_declined"
OVERWRITE_MINUTES = 15
# A negation up to four words before "ghi đè" in the same clause ("không cần ghi đè", "đừng có ghi đè nữa").
# Compared folded, except "đừng": folded it is "dung" like "đúng" (right), so only "đừng", or "dung" typed
# without accents, counts.
OVERWRITE_NEGATIONS = {'khong', 'ko', 'k', 'chua', 'khoi', 'chang', 'cam'}
# "đưa lịch … lên Google" for reminders saved before (mirror_request): the numbers asked ([] = every upcoming one),
# read once by calendar_mirror when it fixes the draft's list. The draft is confirmed with the «Cho phép một lần» card
# like every write to Google (skills review 2026-12-08: a typed "ok" within 15 minutes used to send it).
MIRROR_ASK = "calendar_mirror_ask"
# Left by the old 15-minute draft in saved chat states; dropped on the next mirror request.
MIRROR_DRAFT = "calendar_mirror_draft"
# The reminder google_copy_offer last offered to Google: offered once.
GOOGLE_COPY_OFFERED = "calendar_google_copy_offered"
# Only Google Calendar reminds. A new event drafted while Google is not signed in (task['google_off']) is saved on this
# computer without a reminder and its preview says so; signing in before "chốt" puts it on Google (google_since_draft).
GOOGLE_OFF_NOTE = ("\n⚠️ Google Calendar chưa kết nối (hoặc phiên đăng nhập đã hết) nên lịch này sẽ chỉ lưu trên máy, "
                   "không có thông báo nhắc. Muốn được nhắc: bấm «Kết nối Google Calendar» bên dưới trước khi cho phép.")
# An event of this computer without a Google copy, when it is edited or just saved.
NOT_ON_GOOGLE_NOTE = ("\n⚠️ Lịch này chưa có trên Google Calendar nên sẽ không có thông báo nhắc. Muốn được nhắc: kết nối "
                      "Google ở trang Kết nối, rồi nhắn “đưa tất cả lịch cũ lên Google”.")


class GoogleMirrorMixin:
    @staticmethod
    def forget_deleted_google_copies(remote, begin, finish):
        """Remove saved copies of app-made Google events that have an occurrence in [begin, finish) but no longer
        exist on Google; returns their titles (skills review #27)."""
        present = {item.get("local_id") for item in remote if item.get("local_id")}
        gone = []
        for event, source in private_graph.schedule_sources():
            if source != "google-confirmed" or event.get("id") in present:
                continue
            if schedule_times.readable_occurrences(event, begin, finish):
                private_graph.remove_event(event["id"])
                gone.append(event.get("title") or event["id"])
        return gone

    def need_google(self):
        """Ask to set up or sign in to Google."""
        return GoogleMirrorMixin.google_sign_in()  # not self: callers may use it unbound

    @staticmethod
    def google_sign_in():
        if google_calendar.client_file() is None:
            return reply("Chưa cấu hình kết nối Google Calendar. Cần thiết lập OAuth một lần theo hướng dẫn; sau đó nhắn 'kết nối Google'. Công việc của bạn được giữ để tiếp tục sau khi kết nối.", "setup_required", [{"type": "setup_google", "url": "/connections/google", "label": "Hướng dẫn thiết lập Google Calendar"}])
        return reply("Mình cần bạn đăng nhập Google và cấp quyền Calendar. Sau khi cấp quyền, cuộc chat sẽ tiếp tục công việc đang chờ.", "authentication_required", [{"type": "connect_google", "label": "Đăng nhập Google"}])

    @staticmethod
    def google_off_action():
        """The button beside a draft that will not remind (GOOGLE_OFF_NOTE): after the sign-in the page continues the
        chat and ``google_since_draft`` puts the draft on Google too."""
        if google_calendar.client_file() is None:
            return {"type": "setup_google", "url": "/connections/google", "label": "Kết nối Google Calendar"}
        return {"type": "connect_google", "label": "Kết nối Google Calendar"}

    @staticmethod
    def google_unavailable(exc, action):
        """The reply line when Google could not be reached at all; the local change stands. ``action``: 'thêm vào'…"""
        if isinstance(exc, google_calendar.GoogleUnreachable):
            return f'\nChưa {action} Google Calendar (không kết nối được Google); lịch đã đổi trên máy, Google chưa nhắc theo thay đổi này.'
        if exc.status_code == 401:
            return f'\nChưa {action} Google Calendar: phiên Google đã hết hiệu lực, hãy kết nối lại Google.'
        return f'\nChưa {action} Google Calendar: {exc.detail}'

    @staticmethod
    def remote_line(item):
        """'Tên trong app: “tên trên Google”, 27/11 20:00–20:30' for an event edited on Google (skill_specs 7.3 E4)."""
        remote = item.get('remote') or {}
        try:
            start = datetime.fromisoformat(remote['start']).astimezone(LOCAL_TZ)
            end = datetime.fromisoformat(remote['end']).astimezone(LOCAL_TZ)
            when = f'{start:%d/%m %H:%M}–{end:%H:%M}'
        except (KeyError, TypeError, ValueError):
            when = 'chưa đọc được giờ'
        return f"{item['title']}: “{remote.get('title') or item['title']}”, {when}"

    @staticmethod
    def copy_to_google(events, updating=False, retry=None, overwrite=None, force=False):
        """Mirror events just saved or edited (``google_copy``) to Google Calendar; returns a reply line.

        The local save already happened and stays whatever Google answers. Google event IDs come from the local
        IDs, so sending again never makes a second copy; an event missing on Google is created again. An event
        edited on Google since is left as the student made it (ETag). The copy is not indexed: the saved one is.
        Events Google did not take are added to ``retry`` ({id, title}) for "tiếp tục" (resume_idle); events edited on
        Google since the app's last write are left alone and added to ``overwrite`` for "ghi đè lên Google"."""
        verb = 'cập nhật' if updating else 'thêm'
        where = 'trên' if updating else 'vào'
        try:
            results = google_calendar.publish_chat_events(events, force=force)
        except HTTPException as exc:
            if retry is not None:
                retry.extend({'id': event['id'], 'title': event['title']} for event in events)
            return GoogleMirrorMixin.google_unavailable(exc, f'{verb} {where}')
        if retry is not None:
            retry.extend({'id': item['id'], 'title': item['title']} for item in results if item['status'] in {'failed', 'unauthorized'})
        # The etag of this write: the next one sees an edit made on Google in between (publish_event).
        calendar_store.set_google_etags({item['id']: item.get('etag') for item in results if item.get('etag')})
        unsent = [item['title'] for item in results if item['status'] in {'failed', 'unauthorized'}]
        changed = [item for item in results if item['status'] == 'changed']
        if overwrite is not None:
            overwrite.extend({'id': item['id'], 'title': item['title']} for item in changed)
        done = len(results) - len(unsent) - len(changed)
        if not unsent and not changed:
            return (f'\nĐã {verb} {where} Google Calendar' + ('.' if updating else ' (Google cũng sẽ nhắc theo số phút nhắc trước).'))
        note = f'\nĐã {verb} {done}/{len(results)} lịch {where} Google Calendar.'
        if changed:
            note += '\nKhông ghi đè vì đã được sửa trên Google; bản trên Google hiện là:\n' + '\n'.join(
                '• ' + GoogleMirrorMixin.remote_line(item) for item in changed)
        if unsent:
            reason = ('phiên Google đã hết hiệu lực, hãy kết nối lại Google' if any(item['status'] == 'unauthorized' for item in results)
                      else 'lỗi khi gửi hoặc lịch đã bị xóa trên Google')
            note += f" Chưa {verb} được: {', '.join(unsent)} ({reason}); Google chưa nhắc theo thay đổi này."
        return note

    @staticmethod
    def remove_from_google(events, retry=None):
        """Delete the Google copies of events just deleted on this machine; returns a reply line.
        Copies not deleted for a reason worth retrying are added to ``retry`` ({id, title})."""
        known = {'sr' + event['id'].replace('-', ''): event.get('google_etag') for event in events}
        try:
            targets = google_calendar.resolve_private_events([{'id': event['id'], 'title': event['title']} for event in events])
            # A copy edited on Google since the app's last write is not deleted (its etag there differs).
            edited = [target for target in targets
                      if known.get(target['id']) and target.get('etag') and target['etag'] != known[target['id']]]
            results = google_calendar.remove_calendar_events([target for target in targets if target not in edited])
            results += [{'id': target['id'], 'title': target['title'], 'status': 'changed'} for target in edited]
        except HTTPException as exc:
            if retry is not None:
                retry.extend({'id': event['id'], 'title': event['title']} for event in events)
            return GoogleMirrorMixin.google_unavailable(exc, 'xóa trên')
        if retry is not None:
            # Results carry the Google ID ("sr" + local hex); the local ID is what the retry looks up.
            local = {'sr' + event['id'].replace('-', ''): event for event in events}
            retry.extend({'id': local[item['id']]['id'], 'title': item['title']} for item in results
                         if item['status'] == 'failed' and item['id'] in local)
        failed = [item['title'] for item in results if item['status'] == 'failed']
        changed = [item['title'] for item in results if item['status'] == 'changed']
        if not failed and not changed:
            return '\nĐã xóa cả bản trên Google Calendar.'
        note = ''
        if changed:
            note += f"\nChưa xóa trên Google vì vừa được sửa ở đó: {', '.join(changed)}; hãy tự xóa trên Google nếu vẫn muốn."
        if failed:
            note += f"\nChưa xóa được trên Google Calendar: {', '.join(failed)}; hãy thử lại sau hoặc xóa trên Google."
        return note

    def resume_idle(self, state):
        if state.pop(GOOGLE_OVERWRITE_DECLINED, False):
            state.pop(GOOGLE_OVERWRITE, None)
            return reply('Đã bỏ yêu cầu ghi đè; bản trên Google Calendar được giữ nguyên '
                         '(lịch trên máy vẫn theo bản trong ứng dụng).', 'done', links=[])
        if state.pop(GOOGLE_OVERWRITE_NOW, False) and state.get(GOOGLE_OVERWRITE):
            return self.overwrite_google(state)
        if state.get(GOOGLE_RETRY) and not self.run_held(state) and self.retry_fresh(state):
            return self.retry_google(state)
        return self.google_copy_offer(state)

    @staticmethod
    def google_since_draft(task, events):
        """A reminder drafted while Google was not signed in (task['google_off']), signed in since ("tiếp tục" after
        the sign-in) and not confirmed yet: it goes to Google too, as one drafted while connected; the preview drawn
        next says so before anything is saved."""
        if task.get('google_off') and not task.get('confirmed') and google_calendar.has_session():
            task.pop('google_off')
            task['also_google'] = True
            for event in events:
                event['google_copy'] = True

    @staticmethod
    def upcoming(event, now, days=366):
        """The event's next start within ``days``, or None (past, or a row that cannot be read)."""
        found = next(iter(schedule_times.readable_occurrences(event, now, now + timedelta(days=days))), None)
        return found[0] if found else None

    def google_copy_offer(self, state):
        """'tiếp tục' with nothing waiting, typically the page's own message after signing in to Google: the reminder
        this chat saved last, still on this computer only, is offered to Google once. None otherwise, and always while
        an agent run waits to be resumed (that "tiếp tục" is the run's)."""
        event_id = state.get('last_calendar_event_id')
        if not event_id or self.run_held(state) or state.get(GOOGLE_COPY_OFFERED) == event_id or not google_calendar.has_session():
            return None
        event = next((item for item in calendar_store.all_events() if item['id'] == event_id), None)
        start = self.upcoming(event, now_local()) if event and not event.get('google_copy') else None
        if not start:
            return None
        state[GOOGLE_COPY_OFFERED] = event_id
        return reply(f"Google Calendar đã kết nối. Lịch «{event['title']}» ({start:%H:%M %d/%m}) đã lưu trước đó, "
                     f"lúc Google chưa kết nối, nên chưa có thông báo nhắc. Nhắn “đưa lịch {event['title']} lên Google” "
                     "để xem trước và cho phép thêm nó vào Google Calendar.", 'needs_information', links=[])

    def calendar_mirror(self, intent, state, session):
        """Reminders saved on this computer only (no google_copy) get a Google copy, through the «Cho phép một lần»
        card like any write to Google. Drafted by the agent's draft_google_copy (``intent.query`` picks them by title;
        empty = every upcoming one) or by a typed "đưa lịch số 2 / tất cả lịch cũ lên Google" (mirror_request: the
        numbers of the list just read, in ``state[MIRROR_ASK]``). The list is fixed on the draft and read again when
        confirmed (an event deleted or mirrored meanwhile is skipped). Without a Google session the sign-in is asked;
        the draft waits and "tiếp tục" redraws it."""
        task = state['pending']
        numbers = state.pop(MIRROR_ASK, None)
        if not google_calendar.has_session():
            if numbers is not None:
                state[MIRROR_ASK] = numbers  # still the student's choice when "tiếp tục" redraws after the sign-in
            return self.need_google()
        saved = {event['id']: event for event in calendar_store.all_events()}
        if 'mirror_ids' not in task and numbers:
            listed = state.get('listed') or []
            if any(number < 1 or number > len(listed) for number in numbers):
                state['pending'] = None
                return reply('Số thứ tự không có trong danh sách vừa đọc. Hãy nhắn “xem lịch” rồi chọn số; chưa gửi gì.',
                             'needs_information')
            task['mirror_ids'] = list(dict.fromkeys(listed[number - 1].get('local_id') for number in numbers
                                                    if calendar_store.is_local(listed[number - 1])))
        if 'mirror_ids' not in task:
            now, wanted = now_local(), fold(intent.query or '').strip()
            task['mirror_ids'] = [event_id for event_id, event in saved.items()
                                  if not event.get('google_copy') and (not wanted or wanted in fold(event.get('title', '')))
                                  and self.upcoming(event, now)]
        targets = [saved[event_id] for event_id in task['mirror_ids']
                   if event_id in saved and not saved[event_id].get('google_copy')]
        if not targets:
            state['pending'] = None
            return reply('Không có lịch nhắc nào cần đưa lên Google Calendar' + (f' khớp «{intent.query}»' if intent.query else '')
                         + ' (các lịch đó đã có trên Google, đã qua, hoặc không phải lịch nhắc lưu trên máy).',
                         'needs_information', links=[])
        if not task.get('confirmed'):
            task['awaiting_confirmation'] = True
            return reply(f'Sẽ thêm {len(targets)} lịch vào Google Calendar (Google sẽ nhắc theo số phút nhắc trước):\n'
                         + self.schedule_table(targets) + calendar_preview.series_counts(targets)
                         + '\nTừ đó, sửa hoặc xóa các lịch này sẽ đổi cả trên Google.', 'awaiting_confirmation', links=[])
        marked = calendar_store.mark_events({event['id']: {'google_copy': True} for event in targets})
        state['pending'] = None
        retry, overwrite = [], []
        note = (self.copy_to_google(marked, retry=retry, overwrite=overwrite) + self.keep_google_retry(state, retry)
                + self.keep_google_overwrite(state, overwrite))
        return reply('Đưa lịch lên Google Calendar:' + note, 'partial' if retry else 'done', links=[])

    @staticmethod
    def mirror_request(intent, state, words):
        """'đưa lịch số 2 lên Google' / 'đưa tất cả lịch cũ lên Google': reminders saved before Google was
        connected (no google_copy) get a Google copy too. The turn becomes a calendar_mirror draft, confirmed with
        the «Cho phép một lần» card. Returns True when this turn is that request."""
        if state.get('pending'):
            return False
        state.pop(MIRROR_DRAFT, None)
        if not (re.search(r'\b(len|sang|vao) google\b', words) and re.search(r'\b(dua|dong bo|day|chuyen|them)\b', words)
                and re.search(r'\b(lich so|so \d|tat ca|lich cu|cac lich|nhung lich)', words)):
            return False
        if intent.action == 'calendar_add' and any(event.start for event in intent.events):
            return False  # a new reminder to put on Google, not saved ones
        state[MIRROR_ASK] = [int(value) for value in re.findall(r'\d+', words)]
        intent.action, intent.continuation, intent.query, intent.clarification = 'calendar_mirror', False, '', None
        return True

    @staticmethod
    def keep_google_overwrite(state, overwrite):
        """Remember reminders edited on Google that the app left alone; returns the question for the reply."""
        if not overwrite:
            return ''
        state[GOOGLE_OVERWRITE] = {'jobs': overwrite, 'at': now_local().isoformat()}
        return ('\nNhắn “ghi đè lên Google” trong 15 phút để thay bằng bản trong ứng dụng; không nhắn thì bản trên Google giữ nguyên '
                '(lịch trên máy vẫn theo bản trong ứng dụng).')

    @staticmethod
    def overwrite_answer(state, question):
        """'yes' / 'no' when this message answers keep_google_overwrite's question, else None.

        Only the whole words "ghi đè" count, and a negation before them ("không/đừng/chưa/khỏi … ghi đè") is a no;
        any negated "ghi đè" in the message makes it a no.
        The question lasts OVERWRITE_MINUTES; an older one (or one saved before it carried a time) is dropped."""
        if state.get('pending') or not state.get(GOOGLE_OVERWRITE):
            return None
        if not GoogleMirrorMixin.overwrite_jobs(state):
            state.pop(GOOGLE_OVERWRITE, None)
            return None
        said = None
        for clause in re.split(r'[,.;:!?…\n]+', unicodedata.normalize('NFC', (question or '').lower())):
            raw = re.findall(r'\w+', clause)
            folded = [fold(word) for word in raw]
            for index in range(len(folded) - 1):
                if folded[index:index + 2] != ['ghi', 'de']:
                    continue
                before = range(max(0, index - 4), index)
                if any(folded[i] in OVERWRITE_NEGATIONS or raw[i] in {'đừng', 'dung'} for i in before):
                    return 'no'
                said = 'yes'
        return said

    @staticmethod
    def overwrite_jobs(state):
        """The reminders waiting for "ghi đè lên Google", or [] once the question is older than OVERWRITE_MINUTES."""
        kept = state.get(GOOGLE_OVERWRITE)
        try:
            fresh = now_local() - datetime.fromisoformat(kept['at']) < timedelta(minutes=OVERWRITE_MINUTES)
        except (KeyError, TypeError, ValueError):
            fresh = False
        return list(kept.get('jobs') or []) if fresh else []

    def overwrite_google(self, state):
        """'ghi đè lên Google': write the app's current version over the edit made on Google."""
        jobs = self.overwrite_jobs(state)
        state.pop(GOOGLE_OVERWRITE, None)
        if not jobs:
            return reply('Yêu cầu ghi đè đã quá 15 phút; chưa ghi gì lên Google. Bản trên Google được giữ nguyên.',
                         'needs_information')
        current = {event['id']: event for event in calendar_store.all_events()}
        send = [current[job['id']] for job in jobs if current.get(job['id'], {}).get('google_copy')]
        if not send:
            return reply('Các lịch đó không còn trên máy; chưa ghi gì lên Google.', 'needs_information')
        retry = []
        note = self.copy_to_google(send, updating=True, retry=retry, force=True) + self.keep_google_retry(state, retry)
        return reply('Ghi đè lên Google Calendar:' + note, 'partial' if retry else 'done', links=[])

    @staticmethod
    def run_held(state):
        return (state.get('agent_run') or {}).get('status') in HELD_RUN

    @staticmethod
    def retry_fresh(state):
        """The retry list is younger than RETRY_HOURS (or has no time: saved before it was kept); an old one is
        dropped, so a "tiếp tục" days later does not write to Google."""
        at = state.get(GOOGLE_RETRY_AT)
        if at is None:
            return True
        try:
            fresh = now_local() - datetime.fromisoformat(at) < timedelta(hours=RETRY_HOURS)
        except (TypeError, ValueError):
            fresh = False
        if not fresh:
            state.pop(GOOGLE_RETRY, None)
            state.pop(GOOGLE_RETRY_AT, None)
        return fresh

    @staticmethod
    def keep_google_retry(state, retry):
        """Remember Google copies left behind; returns the hint for the reply ('' when nothing is left)."""
        if not retry:
            return ''
        jobs = {job['id']: job for job in [*state.get(GOOGLE_RETRY, []), *retry]}
        state[GOOGLE_RETRY] = list(jobs.values())
        state[GOOGLE_RETRY_AT] = now_local().isoformat()
        return '\nNhắn “tiếp tục” để gửi lại phần Google Calendar.'

    def retry_google(self, state):
        """'tiếp tục' after a Google copy failed: bring each listed reminder on Google in line with this machine now.
        A reminder still saved here is sent again as it is now; one deleted here meanwhile is deleted on Google."""
        jobs = state.pop(GOOGLE_RETRY)
        state.pop(GOOGLE_RETRY_AT, None)
        current = {event['id']: event for event in calendar_store.all_events()}
        send = [current[job['id']] for job in jobs if current.get(job['id'], {}).get('google_copy')]
        remove = [job for job in jobs if job['id'] not in current]
        retry, overwrite = [], []
        note = (self.copy_to_google(send, updating=True, retry=retry, overwrite=overwrite) if send else '') + (
            self.remove_from_google(remove, retry=retry) if remove else '')
        note += self.keep_google_retry(state, retry) + self.keep_google_overwrite(state, overwrite)
        return reply('Gửi lại phần Google Calendar:' + (note or '\nKhông còn gì cần gửi.'),
                     'partial' if retry else 'done', links=[])

    @staticmethod
    def forget_google_event(target):
        """Mirror a Google delete in the local copy: one instance of an app-made series becomes a skipped date."""
        local_id, original = target.get('local_id'), target.get('original_start')
        if target.get('recurring_event_id') and local_id and original:
            for event, source in private_graph.schedule_sources():
                if event.get('id') == local_id and event.get('recurrence'):
                    try:
                        skipped = datetime.fromisoformat(original.replace('Z', '+00:00')).astimezone(LOCAL_TZ).isoformat()
                    except (TypeError, ValueError):
                        return
                    event['excluded_starts'] = sorted(set(event.get('excluded_starts', [])) | {skipped})
                    private_graph.index_event(event, source=source)
                    return
            return
        private_graph.remove_google_event(target['id'])

    def mirror_delete(self, mirrored, state=None):
        """After a local delete: remove the Google copy of a deleted event, and skip a deleted occurrence of a kept
        series on Google too (its excluded_starts become EXDATEs). Returns a reply line ('' when nothing is mirrored)."""
        if not mirrored:
            return ''
        kept = {event['id']: event for event in calendar_store.all_events() if event['id'] in mirrored}
        removed = [event for event_id, event in mirrored.items() if event_id not in kept]
        retry, overwrite = [], []
        note = self.remove_from_google(removed, retry) if removed else ''
        if kept:
            note += self.copy_to_google(list(kept.values()), updating=True, retry=retry, overwrite=overwrite)
        if state is not None:
            note += self.keep_google_retry(state, retry) + self.keep_google_overwrite(state, overwrite)
        return note

    @staticmethod
    def google_only_matches(begin, finish, query, local_matches, series=False):
        """Google events named like a local delete that are not copies of it (the copy goes with mirror_delete): one
        draft deletes on this computer and on Google (owner, 2026-12-15). Returns (targets, note); a Google that
        cannot be read now leaves the delete local and says so. With `series`, one target per recurring series."""
        if not query or not google_calendar.has_session():
            return [], ''
        try:
            remote = google_calendar.read_calendar(begin, finish, query)
        except Exception:
            return [], '\nChưa đọc được Google Calendar lúc này; lần xóa này chỉ xóa trên máy.'
        local_ids = {match.get('local_id') for match in local_matches}
        targets = [item for item in remote if query.casefold() in item['title'].casefold()
                   and not (item.get('local_id') and item['local_id'] in local_ids)]
        if series:
            one = {}
            for item in targets:
                key = item.get('recurring_event_id') or item['id']
                # The series itself (no etag: the instance's etag is not the series'), named by one of its instances.
                one.setdefault(key, {**item, 'id': key, 'etag': None, 'series': bool(item.get('recurring_event_id'))})
            targets = list(one.values())
        return targets, ''

    def delete_google_only(self, targets):
        """Delete the Google part of a combined draft after the local delete; returns the reply line."""
        if not targets:
            return ''
        try:
            results = google_calendar.remove_calendar_events(targets)
        except Exception:
            return '\nChưa xóa được trên Google Calendar (mất kết nối hoặc phiên Google hết hạn); hãy yêu cầu xóa lại sau.'
        by_id = {target['id']: target for target in targets}
        for item in results:
            if item['status'] == 'deleted' and not by_id.get(item['id'], {}).get('series'):
                self.forget_google_event(by_id.get(item['id'], {'id': item['id']}))
        def described(item):  # with its date and time: many events share a title
            return event_description(by_id[item['id']]) if item['id'] in by_id else item['title']
        deleted = [described(item) for item in results if item['status'] == 'deleted']
        changed = [described(item) for item in results if item['status'] == 'changed']
        failed = [described(item) for item in results if item['status'] == 'failed']
        note = ('\nĐã xóa trên Google Calendar: ' + ', '.join(deleted) + '.') if deleted else ''
        if changed:
            note += '\nTrên Google chưa xóa vì vừa bị sửa sau khi bạn xem: ' + ', '.join(changed) + '.'
        if failed:
            note += '\nTrên Google chưa xóa được: ' + ', '.join(failed) + '; hãy yêu cầu xóa lại sau.'
        return note
