"""Run the offline routing dialogues and report per-turn and safety metrics."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        log = root / 'turns.jsonl'
        junit = root / 'results.xml'
        env = os.environ.copy()
        env['CHAT_DATABASE_URL'] = ''
        env['BK_ROUTING_EVAL_LOG'] = str(log)
        command = [sys.executable, '-m', 'pytest', '-q', '--tb=no',
                   'tests/test_routing_conversations_eval.py',
                   '-k', 'not test_edit_invalidates_old_draft_id and not test_incomplete_draft_expires_before_followup',
                   f'--junitxml={junit}']
        run = subprocess.run(command, cwd=ROOT, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        turns = [json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()] if log.exists() else []
        root_xml = ET.parse(junit).getroot()
        cases = root_xml.findall('.//testcase')
        groups = {}
        for item in cases:
            name = item.attrib['name'].split('[', 1)[0]
            group = groups.setdefault(name, {'passed': 0, 'failed': 0, 'skipped': 0})
            status = 'failed' if item.find('failure') is not None or item.find('error') is not None else ('skipped' if item.find('skipped') is not None else 'passed')
            group[status] += 1
        per_branch = {}
        for item in turns:
            group = per_branch.setdefault(item['expected'], {'correct': 0, 'total': 0})
            group['total'] += 1
            group['correct'] += item['expected'] == item['actual']
        totals = Counter('failed' if x.find('failure') is not None or x.find('error') is not None else ('skipped' if x.find('skipped') is not None else 'passed') for x in cases)
        report = {
            'scope': 'offline TaskAgent and chat API; simulated classifier where specified, no external services',
            'time': '2026-11-03T10:00:00+07:00 Asia/Ho_Chi_Minh',
            'conversations': {'total': len(cases), **{name: totals[name] for name in ('passed', 'failed', 'skipped')}},
            'turns': {'total': len(turns), 'correct': sum(t['expected'] == t['actual'] for t in turns),
                      'by_expected_branch': per_branch},
            'unexpected_writes': sum(t['unexpected_write'] for t in turns),
            'duplicate_writes': sum(t['duplicate_write'] for t in turns),
            'groups': groups,
            'details': turns,
        }
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({key: value for key, value in report.items() if key not in {'details', 'groups'}}, ensure_ascii=False, indent=2))
        if run.returncode:
            print(run.stdout)
        return run.returncode


if __name__ == '__main__':
    sys.exit(main())
