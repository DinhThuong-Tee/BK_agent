"""Explicit live AI probe using invented data and isolated local databases."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import chat_store
from app.core.agent import runtime as agent_runtime
from skills.personal_calendar.scripts import telegram_calendar
from skills.study_profile.scripts import private_graph
from app.core.tasks.task_agent import TaskAgent
from app.schemas import ChatRequest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Send fictional text to the configured intent AI provider.')
    args = parser.parse_args()
    if not args.live:
        parser.error('--live is required; this probe calls a paid AI provider with fictional text only.')
    now = datetime.fromisoformat('2099-10-23T12:00:00+07:00')
    question = 'Ngày mai tìm một tiếng trống trong khoảng 18h đến 22h để ôn môn học giả lập ZZ101, nhắc trước 20 phút; đọc lịch trước rồi lập bảng cho tôi chốt.'
    shapes = []
    original_decide = agent_runtime.decide
    def observe(content):
        try:
            data = json.loads(content)
            shapes.append({'keys': list(data) if isinstance(data, dict) else [],
                           'tool': data.get('tool') if isinstance(data, dict) and agent_runtime.agent_tools.find(str(data.get('tool'))) else '<unknown>',
                           'tool_type': type(data.get('tool')).__name__ if isinstance(data, dict) else type(data).__name__,
                           'arguments_type': type(data.get('arguments')).__name__ if isinstance(data, dict) else None})
        except ValueError:
            shapes.append({'format': 'not-json'})
    def decide(context, timeout):
        return original_decide(context, timeout, response_observer=observe)
    with tempfile.TemporaryDirectory(prefix='fictional-agent-probe-') as directory:
        root = Path(directory)
        with patch.object(chat_store, 'DB_PATH', root / 'chat.db'), \
             patch.object(private_graph, 'DB_PATH', root / 'graph.db'), \
             patch.object(telegram_calendar, 'DB_PATH', root / 'calendar.db'), \
             patch('app.core.tasks.task_agent.now_local', return_value=now), \
             patch.object(agent_runtime, 'decide', side_effect=decide), \
             patch.object(telegram_calendar, 'save_events') as save:
            private_graph.index_event({'id': str(uuid4()), 'title': 'Fictional class ZZ999', 'day': '2099-10-24',
                                       'start': '18:00', 'end': '19:00', 'reminder_minutes': 15}, source='user-confirmed')
            session = uuid4()
            result = TaskAgent().handle(ChatRequest(question=question, session_id=session, request_id=uuid4()))
            state = chat_store.get_state(str(session))
            run = state.get('agent_run') or {}
            draft = (state.get('pending') or {}).get('intent', {}).get('events', [])
            passed = bool(result and result.task_status == 'awaiting_confirmation' and draft
                          and draft[0]['day'] == '2099-10-24' and draft[0]['start'] >= '19:00'
                          and draft[0]['reminder_minutes'] == 20 and not save.called)
            print(json.dumps({'passed': passed, 'status': result.task_status if result else 'advisory',
                              'agent_created': bool(run), 'run_status': run.get('status'),
                              'failure_type': run.get('failure_type'),
                              'decision_shapes': shapes,
                              'steps': [item['tool'] for item in run.get('trace', [])],
                              'draft_day': draft[0]['day'] if draft else None,
                              'draft_start': draft[0]['start'] if draft else None,
                              'external_write': save.called}))
            return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
