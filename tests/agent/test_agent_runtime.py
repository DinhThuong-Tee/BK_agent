import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app import chat_store
from app.core.agent import runtime as agent_runtime
from app.core.agent import tools as agent_tools
from app.core.tasks import intents as task_intents
from app.core.tasks import memory as task_memory
from app.skill_runtime.personal_calendar import agent_data as calendar_data
from app.skill_runtime.personal_calendar import agent_tools as calendar_tools
from app.skill_runtime.personal_calendar import calendar_store
from mcp_servers.services.study_profile import private_graph
from app.core.tasks.task_agent import TaskAgent
from app.schemas import ChatRequest
from app.core.tasks.intent_schema import Intent
from app.core.skills.api import ToolRetry


class AgentRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.now = datetime.fromisoformat('2026-10-23T12:00:00+07:00')
        self.session = str(uuid4())
        self.agent = TaskAgent()
        self.patches = [patch.object(chat_store, 'DB_PATH', self.root / 'chat.db'),
                        patch.object(private_graph, 'DB_PATH', self.root / 'graph.db'),
                        patch.object(calendar_store, 'DB_PATH', self.root / 'calendar.db'),
                        patch('app.core.tasks.task_agent.now_local', return_value=self.now),
                        patch.object(calendar_data.google_calendar, 'TOKEN_FILE', self.root / 'missing-token')]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def decision(self, name, **kwargs):
        return agent_runtime.Decision(tool=name, arguments=kwargs)

    def run_agent(self, decide, state=None, intent=None):
        state = state if state is not None else {'pending': None, 'history': []}
        with patch.object(agent_runtime, 'decide', side_effect=decide):
            result = agent_runtime.run(self.agent, intent or Intent(action='agent_run'), state, self.session,
                                       self.now, 'Find a free hour to study tomorrow evening.')
        return result, state

    def range_args(self):
        return dict(from_day='2026-10-24', to_day='2026-10-24')

    def test_read_find_draft_then_confirmation_creates_once(self):
        def decide(context, timeout):
            observations = context['observations']
            if not observations:
                return self.decision('read_schedule', **self.range_args())
            if observations[-1]['tool'] == 'read_schedule':
                return self.decision('find_free_slots', **self.range_args(), duration_minutes=60,
                                     window_start='18:00', window_end='22:00')
            slot = observations[-1]['result']['slots'][0]
            return self.decision('draft_calendar', slot_id=slot['slot_id'], title='Study', reminder_minutes=20)
        with patch.object(calendar_store, 'save_events') as save:
            result, state = self.run_agent(decide)
        save.assert_not_called()
        self.assertEqual(result.task_status, 'awaiting_confirmation')
        self.assertEqual(state['pending']['intent']['events'][0]['start'], '18:00:00')
        self.assertIn('20', result.answer)
        self.assertEqual(state['agent_run']['status'], 'drafted')
        self.assertEqual(calendar_store.all_events(), [])
        persisted = chat_store.get_state(self.session)
        self.assertEqual(persisted['agent_run']['id'], state['agent_run']['id'])
        # Direct run_agent() bypasses the chat entrypoint that normally stamps the preview.
        persisted['pending']['expires_at'] = (self.now + timedelta(minutes=15)).isoformat()
        chat_store.put_state(self.session, persisted)
        request = ChatRequest(question='chốt lịch', session_id=self.session, request_id=uuid4(),
                              draft_id=persisted['pending']['id'])
        with patch.object(task_intents, 'extract', return_value=Intent(action='confirm')):
            result = self.agent.handle(request)
            again = self.agent.handle(request)
        self.assertEqual(result.task_status, 'done')
        self.assertEqual(result, again)
        self.assertEqual(len(calendar_store.all_events()), 1)

    def test_busy_class_and_recurring_personal_event_are_excluded(self):
        events = [dict(id='class', title='Class', day='2026-10-24', start='18:00', end='19:00'),
                  dict(id='weekly', title='Work', day='2026-10-17', start='19:00', end='20:00', recurrence=['RRULE:FREQ=WEEKLY;BYDAY=SA'])]
        with patch.object(private_graph, 'schedule', return_value=events):
            args = calendar_tools.FreeSlots(**self.range_args(), duration_minutes=60, window_start='18:00', window_end='22:00')
            result = agent_tools.execute_read('find_free_slots', args, {}, self.now)
        self.assertEqual(result['slots'][0]['start'], '20:00')

    def test_free_slots_excludes_past_and_honors_weekdays(self):
        args = calendar_tools.FreeSlots(from_day='2026-10-23', to_day='2026-10-25', duration_minutes=60,
                                    window_start='08:00', window_end='10:00', weekdays=[4, 6])
        slots = calendar_tools.free_slots(args, [], self.now)
        self.assertTrue(all(item['day'] == '2026-10-25' for item in slots))

    def test_unknown_tool_never_dispatches(self):
        with patch.object(calendar_store, 'save_events') as save:
            result, state = self.run_agent([self.decision('browser_exec', command='anything')])
        save.assert_not_called()
        self.assertEqual(result.task_status, 'needs_information')

    def three_sessions(self, choose):
        """Find two-hour slots for three days, then draft with ``choose(slots)`` as the arguments."""
        days = dict(from_day='2026-10-24', to_day='2026-10-26')

        def decide(context, timeout):
            observations = context['observations']
            if not observations:
                return self.decision('find_free_slots', **days, duration_minutes=120, window_start='08:00', window_end='12:00')
            return self.decision('draft_calendar', title='Ôn thi', **choose(observations[-1]['result']['slots']))
        return decide

    def test_found_slot_also_goes_to_google_when_connected(self):
        # The drafted reminder names no channel: with Google connected it is mirrored there too, as in a typed request.
        from app.skill_runtime.connections import google_calendar
        def decide(context, timeout):
            observations = context['observations']
            if not observations:
                return self.decision('find_free_slots', **self.range_args(), duration_minutes=60,
                                     window_start='18:00', window_end='22:00')
            return self.decision('draft_calendar', slot_id=observations[-1]['result']['slots'][0]['slot_id'], title='Study')
        with patch.object(google_calendar, 'has_session', return_value=True):
            result, state = self.run_agent(decide)
        self.assertEqual(result.task_status, 'awaiting_confirmation')
        self.assertTrue(state['pending']['also_google'])
        self.assertIn('thêm vào Google Calendar', result.answer)

    def test_several_sessions_are_one_draft(self):
        # skill_specs 7.6 WF-07: "3 buổi trống … rồi đặt lịch" drafts all three, not one.
        def first_each_day(slots):
            picked = {}
            for slot in slots:
                picked.setdefault(slot['day'], slot['slot_id'])
            return {'slot_ids': list(picked.values())}
        with patch.object(calendar_store, 'save_events') as save:
            result, state = self.run_agent(self.three_sessions(first_each_day))
        save.assert_not_called()
        self.assertEqual(result.task_status, 'awaiting_confirmation')
        events = state['pending']['intent']['events']
        self.assertEqual([event['day'] for event in events], ['2026-10-24', '2026-10-25', '2026-10-26'])
        self.assertEqual(len(state['agent_run']['trace'][-1]['result']['slots']), 3)

    def test_an_exam_plan_is_one_draft_with_a_title_per_session(self):
        # skills/exam_planning/SKILL.md step 5: the spread search, then sessions; nothing is saved before the card.
        def decide(context, timeout):
            if not context['observations']:
                return self.decision('find_free_slots', from_day='2026-10-24', to_day='2026-10-26', duration_minutes=90,
                                     window_start='19:00', window_end='22:00', strategy='spread', max_minutes_per_day=90)
            return self.decision('draft_calendar', sessions=[
                {'slot_id': '2026-10-24T19:00', 'title': 'Giải tích – chương 1 (học mới)', 'description': '10 bài tập'},
                {'slot_id': '2026-10-25T19:00', 'title': 'Vật lý – chương 2 (ôn lại)'}])
        with patch.object(calendar_store, 'save_events') as save:
            result, state = self.run_agent(decide)
        save.assert_not_called()
        self.assertEqual(result.task_status, 'awaiting_confirmation')
        for shown in ('Giải tích – chương 1 (học mới)', 'Vật lý – chương 2 (ôn lại)', '10 bài tập'):
            self.assertIn(shown, result.answer)
        self.assertEqual([event['title'] for event in state['pending']['intent']['events']],
                         ['Giải tích – chương 1 (học mới)', 'Vật lý – chương 2 (ôn lại)'])

    def test_overlapping_sessions_are_refused(self):
        # Candidate slots step 30 minutes, so 08:00–10:00 and 08:30–10:30 overlap.
        decide = self.three_sessions(lambda slots: {'slot_ids': [slots[0]['slot_id'], slots[1]['slot_id']]})
        calls = iter([decide, decide, lambda context, timeout: self.decision('ask', question='Chọn lại?')])
        result, state = self.run_agent(lambda context, timeout: next(calls)(context, timeout))
        self.assertIsNone(state['pending'])
        self.assertIn('chồng nhau', json.dumps(state['agent_run']['trace'], ensure_ascii=False))

    def test_more_sessions_continue_the_drafted_run(self):
        # skill_specs 7.6: "Buổi tối cũng được, thêm 1 buổi nữa" after the draft keeps the same goal.
        result, state = self.run_agent(self.three_sessions(lambda slots: {'slot_id': slots[0]['slot_id']}))
        first_run, first_draft = state['agent_run']['id'], state['pending']['id']
        draft_two = self.three_sessions(lambda slots: {'slot_ids': [slots[0]['slot_id'], slots[-1]['slot_id']]})

        def decide(context, timeout):
            if context['observations'] and context['observations'][-1]['tool'] == 'draft_calendar':
                context = {**context, 'observations': []}  # the model searches again before the new draft
            return draft_two(context, timeout)
        result, state = self.run_agent(decide, state, Intent(action='agent_run', continuation=True, query='thêm 1 buổi nữa'))
        self.assertEqual(state['agent_run']['id'], first_run)
        self.assertNotEqual(state['pending']['id'], first_draft)
        self.assertEqual(len(state['pending']['intent']['events']), 2)
        self.assertNotIn(first_draft, [item['id'] for item in state.get('task_archive', [])])

    def test_invented_slot_cannot_create_draft(self):
        result, state = self.run_agent([self.decision('draft_calendar', slot_id='invented', title='Study'),
                                      self.decision('ask', question='Which day?')])
        self.assertIsNone(state['pending'])
        self.assertEqual(calendar_store.all_events(), [])

    def test_repeated_tool_call_stops_loop(self):
        d = self.decision('read_schedule', **self.range_args())
        result, state = self.run_agent([d, d])
        self.assertEqual(result.task_status, 'needs_information')
        self.assertEqual(len(state['agent_run']['trace']), 1)

    def test_invalid_arguments_are_observed_not_executed(self):
        result, state = self.run_agent([self.decision('read_schedule', from_day='2026-10-24', to_day='2028-10-24'),
                                      self.decision('ask', question='Choose a shorter range?')])
        self.assertEqual(result.task_status, 'needs_information')
        self.assertIn('error', state['agent_run']['trace'][0])

    def test_read_graph_with_words_reads_the_whole_profile(self):  # T-WF-10
        private_graph.parse_and_index_document({'facts': [{'code': 'MI1114', 'grade': 'A', 'credits': 3},
                                                          {'code': 'IT1110', 'grade': 'B+', 'credits': 4}]})
        read = lambda query: agent_tools.execute_read('read_graph', agent_tools.find('read_graph').arguments(query=query), {}, self.now)
        labels = lambda result: {node['label'] for node in result['nodes']}
        everything = labels(read(''))
        self.assertTrue({'MI1114', 'IT1110'} <= everything)
        self.assertEqual(labels(read('điểm, tín chỉ, môn đã học')), everything)  # was: nothing
        narrowed = labels(read('mi 1114'))
        self.assertIn('MI1114', narrowed)
        self.assertNotIn('IT1110', narrowed)
        self.assertEqual(labels(read('XX9999')), everything)  # a code with nothing saved: everything, not nothing

    def test_step_limit_persists_unfinished_run(self):
        choices = [self.decision('read_graph', query=str(i)) for i in range(6)]
        result, state = self.run_agent(choices)
        self.assertEqual(result.task_status, 'waiting')
        self.assertEqual(state['agent_run']['status'], 'paused_limit')
        self.assertEqual(len(state['agent_run']['trace']), 6)

    def test_a_long_run_keeps_its_first_steps(self):
        # 8 steps used to keep only the last 6 observations: the first reads (a skill_view) vanished from the model's
        # context and from the answer at finish.
        seen = []
        choices = iter([self.decision('skill_view', skill='personal-calendar'),
                        *[self.decision('read_graph', query=str(i)) for i in range(6)],
                        self.decision('ask', question='Còn gì nữa?')])

        def decide(context, timeout):
            seen.append(context['observations'])
            return next(choices)
        with patch.object(agent_runtime, 'limits', return_value=(8, 120)):
            result, state = self.run_agent(decide)
        self.assertEqual(result.task_status, 'needs_information')
        self.assertEqual(len(state['agent_run']['trace']), 7)
        self.assertEqual([item['tool'] for item in seen[-1]], ['skill_view', *['read_graph'] * 6])
        self.assertIn('content', seen[-1][0]['result'])

    def test_observations_fold_old_large_results_into_one_line(self):
        big = {'nodes': [{'label': 'x' * 100}] * 120}  # ~14 000 characters each
        trace = [{'tool': 'skill_view', 'arguments': {}, 'result': {'content': 'hướng dẫn'}},
                 {'tool': 'read_graph', 'arguments': {'query': 'a'}, 'result': big},
                 {'tool': 'read_schedule', 'error': 'Sai ngày.'},
                 {'tool': 'read_graph', 'arguments': {'query': 'b'}, 'result': big},
                 {'tool': 'read_graph', 'arguments': {'query': 'c'}, 'result': big}]
        shown = agent_runtime.observations(trace)
        self.assertEqual([item['tool'] for item in shown], [item['tool'] for item in trace])
        self.assertEqual(shown[0], trace[0])  # guidance stays whole
        self.assertEqual(shown[2], trace[2])  # so does an error
        self.assertEqual(shown[4], trace[4])  # and the newest result
        for item in (shown[1], shown[3]):
            self.assertNotIn('result', item)
            self.assertIn(agent_runtime.OMITTED, item['result_summary'])
        self.assertEqual(shown[1]['arguments'], {'query': 'a'})
        self.assertLessEqual(len(json.dumps(shown, ensure_ascii=False)), agent_runtime.OBSERVATION_CHARS)

    def test_a_note_is_one_short_line_kept_through_folding(self):
        decision = agent_runtime.Decision(tool='read_graph', note='Đã có  lịch.\n' + 'rất dài ' * 60)
        self.assertNotIn('\n', decision.note)
        self.assertLessEqual(len(decision.note), agent_runtime.NOTE_LIMIT)
        work = {'trace': []}
        big = {'nodes': [{'label': 'x' * 100}] * 300}
        agent_runtime.record(work, {'tool': 'read_graph', 'arguments': {}, 'result': big}, 'Cần điểm các môn')
        agent_runtime.record(work, {'tool': 'read_graph', 'arguments': {}, 'result': big})
        shown = agent_runtime.observations(work['trace'])
        self.assertEqual(shown[0]['note'], 'Cần điểm các môn')
        self.assertIn('result_summary', shown[0])
        self.assertNotIn('note', shown[1])

    def test_the_calendar_loop_keeps_no_note(self):
        # Off the main path the legacy prompt asks for no note: one sent anyway is not kept.
        decide = iter([agent_runtime.Decision(tool='read_schedule', arguments=self.range_args(), note='vì sao'),
                       self.decision('ask', question='Còn gì nữa?')])
        result, state = self.run_agent(lambda context, timeout: next(decide))
        self.assertNotIn('note', state['agent_run']['trace'][0])

    def test_trace_is_capped(self):
        work = {'trace': []}
        for i in range(agent_runtime.TRACE_LIMIT + 5):
            agent_runtime.record(work, {'tool': 'read_graph', 'result': {'i': i}})
        self.assertEqual(len(work['trace']), agent_runtime.TRACE_LIMIT)
        self.assertEqual(work['trace'][-1]['result'], {'i': agent_runtime.TRACE_LIMIT + 4})

    def test_api_error_retains_run_and_does_not_leak_exception(self):
        result, state = self.run_agent(TimeoutError('secret-url-and-key'))
        self.assertEqual(result.task_status, 'unavailable')
        self.assertNotIn('secret-url', result.answer)
        self.assertEqual(state['agent_run']['status'], 'interrupted')

    def test_resume_interrupted_loop_reads_again_without_external_write(self):
        _, state = self.run_agent(TimeoutError())
        original = state['agent_run']['id']
        with patch.object(agent_runtime, 'decide', side_effect=[self.decision('read_schedule', **self.range_args()), self.decision('finish')]):
            result = self.agent.execute(Intent(action='resume'), state, self.session)
        self.assertEqual(result.task_status, 'done')
        self.assertEqual(state['agent_run']['id'], original)
        self.assertEqual(calendar_store.all_events(), [])

    def test_free_slots_spread_over_the_range(self):
        # T-WF-08: the first day used to take all 12 places, so three sessions could only land on one day.
        args = calendar_tools.FreeSlots(from_day='2026-10-26', to_day='2026-11-01', duration_minutes=120,
                                     window_start='08:00', window_end='17:00')
        slots = calendar_tools.free_slots(args, [], self.now)
        self.assertEqual(len({slot['day'] for slot in slots}), 7)
        first_day = [slot['start'] for slot in slots if slot['day'] == '2026-10-26']
        self.assertEqual(first_day[:3], ['08:00', '10:00', '12:00'])  # back-to-back slots come before offsets
        self.assertLessEqual(len(slots), calendar_tools.MAX_SLOTS)

    def test_a_google_read_failure_lets_the_run_read_this_computer(self):
        # T-WF-10 / T-X-07: Google not connected stopped the whole run; now the model sees why and reads locally.
        def decide(context, timeout):
            observations = context['observations']
            if not observations:
                return self.decision('read_schedule', **self.range_args(), scope='all')
            if 'error' in observations[-1]:
                return self.decision('read_schedule', **self.range_args(), scope='local')
            return self.decision('finish')
        result, state = self.run_agent(decide)
        self.assertEqual(result.task_status, 'done')
        self.assertIn('Google', state['agent_run']['trace'][0]['error'])
        self.assertEqual(state['agent_run']['trace'][1]['arguments']['scope'], 'local')

    def test_all_calendar_scope_does_not_silently_ignore_google(self):
        args = calendar_tools.FreeSlots(**self.range_args(), scope='all', duration_minutes=60)
        with self.assertRaises(ToolRetry):  # the model is told Google could not be read (never 'free')
            agent_tools.execute_read('find_free_slots', args, {}, self.now)

    def test_google_busy_intervals_excluded(self):
        calendar_data.google_calendar.TOKEN_FILE.write_bytes(b'fake')
        google_event = {'id': 'remote', 'title': 'Remote meeting', 'start': {'dateTime': '2026-10-24T18:00:00+07:00'},
                        'end': {'dateTime': '2026-10-24T19:00:00+07:00'}}
        args = calendar_tools.FreeSlots(**self.range_args(), scope='all', duration_minutes=60, window_start='18:00', window_end='21:00')
        with patch.object(calendar_data.google_calendar, 'read_calendar', return_value=[google_event]):
            result = agent_tools.execute_read('find_free_slots', args, {}, self.now)
        self.assertEqual(result['slots'][0]['start'], '19:00')

    def test_draft_rechecks_slot_after_calendar_changes(self):
        count = 0
        def snapshot(args):
            nonlocal count
            count += 1
            return [] if count == 1 else [{'id': 'new', 'title': 'New event', 'start': '2026-10-24T18:00:00+07:00', 'end': '2026-10-24T22:00:00+07:00'}]
        def decide(context, timeout):
            if not context['observations']:
                return self.decision('find_free_slots', **self.range_args(), duration_minutes=60, window_start='18:00', window_end='22:00')
            return self.decision('draft_calendar', slot_id=context['observations'][-1]['result']['slots'][0]['slot_id'], title='Study')
        with patch.object(calendar_data, 'schedule_snapshot', side_effect=snapshot):
            result, state = self.run_agent(decide)
        self.assertEqual(result.task_status, 'needs_information')
        self.assertIsNone(state['pending'])

    def test_new_run_archives_existing_draft_without_confirming_it(self):
        previous = {'id': str(uuid4()), 'intent': {'action': 'calendar_add', 'events': [{'title': 'Old draft'}]}, 'confirmed': True}
        result, state = self.run_agent([self.decision('ask', question='Which day?')], {'pending': previous})
        self.assertIsNone(state['pending'])
        self.assertEqual(state['task_archive'][0]['id'], previous['id'])
        label = task_memory.switch(state, previous['id'])
        self.assertEqual(label, 'Old draft')
        self.assertFalse(state['pending']['confirmed'])

    def test_read_calendar_preserves_pending_task(self):
        pending = {'id': str(uuid4()), 'intent': {'action': 'course_register', 'semester': '20261'}}
        state = {'pending': pending}
        result = self.agent.execute(Intent(action='calendar_list', calendar_provider='local'), state, self.session)
        self.assertEqual(state['pending'], pending)
        self.assertEqual(result.task_status, 'done')

    def test_archive_and_switch_survive_process_state_reload(self):
        a = {'id': str(uuid4()), 'intent': {'action': 'calendar_add', 'events': [{'title': 'A'}]}}
        b = {'id': str(uuid4()), 'intent': {'action': 'calendar_add', 'events': [{'title': 'B'}]}}
        state = {'pending': a}
        task_memory.archive_pending(state)
        state['pending'] = b
        chat_store.put_state(self.session, state)
        loaded = chat_store.get_state(self.session)
        result = self.agent.execute(Intent(action='task_switch', target_task_id=a['id']), loaded, self.session)
        self.assertEqual(loaded['pending']['id'], a['id'])
        self.assertEqual(loaded['task_archive'][0]['id'], b['id'])
        self.assertIn('A', result.answer)

    def held(self, title):
        return {'id': str(uuid4()), 'intent': {'action': 'calendar_add', 'events': [
            {'title': title, 'day': '2026-10-24', 'start': '09:00', 'end': '10:00'}]}}

    def test_held_work_list_names_id_skill_and_status(self):
        # skill_specs 7.6 tasks_list (WF-11): id, owning skill and status, not only "đang mở/tạm giữ".
        a, b = self.held('Nộp bài'), {**self.held('Họp nhóm'), 'awaiting_confirmation': True}
        state = {'pending': a}
        task_memory.archive_pending(state)
        state['pending'] = b
        answer = self.agent.execute(Intent(action='tasks_list'), state, self.session).answer
        self.assertIn(f"| 1 | {b['id'][:8]} | Họp nhóm | personal-calendar | chờ bạn chốt |", answer)
        self.assertIn(f"| 2 | {a['id'][:8]} | Nộp bài | personal-calendar | tạm giữ |", answer)
        self.assertIn('Hiện chưa có việc nào đang giữ', self.agent.execute(Intent(action='tasks_list'), {}, self.session).answer)

    def test_switching_shows_the_preview_again(self):
        # skill_specs 7.6 task_switch: the step the work stopped at, not "nhắn tiếp tục"; the open task works too.
        a, b = self.held('Nộp bài'), self.held('Họp nhóm')
        state = {'pending': a}
        task_memory.archive_pending(state)
        state['pending'] = b
        result = self.agent.execute(Intent(action='task_switch', target_task_id=a['id']), state, self.session)
        self.assertEqual(result.task_status, 'awaiting_confirmation')
        self.assertTrue(result.answer.startswith('Đã mở lại công việc: Nộp bài.'))
        self.assertIn('09:00', result.answer)
        self.assertFalse(state['pending'].get('confirmed'))
        again = self.agent.execute(Intent(action='task_switch', target_task_id=state['pending']['id']), state, self.session)
        self.assertEqual(again.task_status, 'awaiting_confirmation')

    def test_task_registry_schema_rejects_extra_arguments(self):
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):
            calendar_tools.CalendarDraft(slot_id='x', title='Study', confirmed=True)
        self.assertTrue(agent_tools.catalog()['draft_calendar']['terminal'])

    def test_control_and_negative_confirmation_remain_in_existing_agent(self):
        with patch.object(agent_runtime, 'decide') as decide:
            result = self.agent.execute(Intent(action='confirm'), {'pending': None}, self.session)
        decide.assert_not_called()
        self.assertEqual(result.task_status, 'needs_information')

    def test_finish_uses_actual_tool_results_instead_of_model_claims(self):
        result, state = self.run_agent([self.decision('read_schedule', **self.range_args()), self.decision('finish')])
        self.assertIn('Không có lịch', result.answer)
        self.assertNotIn('Đã lưu', result.answer)

    def test_time_budget_stops_before_tool_dispatch(self):
        with patch.object(agent_runtime.clock, 'monotonic', side_effect=[0, 0, 91]), patch.object(agent_tools, 'execute_read') as read:
            result, state = self.run_agent([self.decision('read_schedule', **self.range_args())])
        read.assert_not_called()
        self.assertEqual(state['agent_run']['status'], 'paused_limit')

    def test_new_endpoint_without_key_never_reuses_previous_provider_key(self):
        from app.core.settings import AppSettings
        with patch.dict(os.environ, {'INTENT_BASE_URL': 'https://different.example/v1', 'INTENT_API_KEY': '', 'DEEPSEEK_API_KEY': 'old-provider-key'}):
            self.assertIsNone(AppSettings().intent_api_key)

    def test_agent_transport_uses_independent_intent_provider(self):
        from types import SimpleNamespace
        with patch.dict(os.environ, {'INTENT_BASE_URL': 'https://agent.example/v1', 'INTENT_API_KEY': 'fake-agent-key', 'INTENT_MODEL': 'fake-agent'}), patch.object(task_intents, 'OpenAI') as client:
            client.return_value.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop', message=SimpleNamespace(content='{"tool":"finish","arguments":{}}'))])
            result = agent_runtime.decide({}, 5)
            self.assertEqual(client.call_args.kwargs['base_url'], 'https://agent.example/v1')
            self.assertEqual(client.call_args.kwargs['api_key'], 'fake-agent-key')
            self.assertEqual(client.return_value.chat.completions.create.call_args.kwargs['model'], 'fake-agent')
            self.assertEqual(result.tool, 'finish')


if __name__ == '__main__':
    unittest.main()
