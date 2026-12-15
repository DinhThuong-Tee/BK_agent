"""What one turn of the agent loop costs, measured offline (no model is called, nothing is paid).

Runs tests/agent/test_turn_cost.py (a fixed seven-turn conversation on the main path, fake models, isolated data by
tests/conftest.py) and prints one row per turn: model calls, prompt tokens of the agent model's calls (tiktoken
``o200k_base``), the tokens a provider's prefix cache can serve and the rest, tool reads, and how often the turn built
the prompt's stable part and the earlier reads. ``--compare <report.json>`` adds the numbers of an earlier report
(``--save``), e.g. one made on the code before a change (git stash).

Usage: .venv\\Scripts\\python.exe -X utf8 scripts/measure_agent_turn_cost.py [--save report.json] [--compare old.json]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEST = 'tests/agent/test_turn_cost.py::test_the_conversation_runs_and_its_cost_is_reported'
COLUMNS = (('model_calls', 'Gọi model'), ('prompt_tokens', 'Token prompt'), ('fresh_tokens', 'Token ngoài cache'),
           ('cached_prefix_tokens', 'Token prefix cache được'), ('tool_reads', 'Tool đọc chạy'),
           ('read_waits', 'Chờ đọc tuần tự'),
           ('stable_builds', 'Dựng phần stable'), ('catalog_builds', 'Dựng danh mục tool'),
           ('earlier_read_builds', 'Gom earlier_reads'))


def measure() -> list[dict]:
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / 'report.json'
        env = {**os.environ, 'TURN_COST_REPORT': str(report)}
        subprocess.run([sys.executable, '-X', 'utf8', '-m', 'pytest', '-q', '-p', 'no:cacheprovider', TEST],
                       cwd=ROOT, env=env, check=False, stdout=subprocess.DEVNULL)
        if not report.is_file():
            raise SystemExit('the measurement did not run: ' + TEST)
        return json.loads(report.read_text(encoding='utf-8'))


def number(value) -> str:
    return '—' if value is None else f"{value:,}".replace(',', '.')


def cell(row: dict, old: dict | None, key: str) -> str:
    return f"{number(old.get(key))} → {number(row.get(key))}" if old else number(row.get(key))


def table(rows: list[dict], older: list[dict] | None) -> str:
    """One row per turn, then the total of the turns both runs have; a scripted turn (``Decision.parallel``, which
    PROTOCOL does not offer yet) is shown after the total and left out of it."""
    olds = {row['turn']: row for row in older or []}
    measured = [row for row in rows if not row.get('scripted_parallel')]
    total = {key: sum(row.get(key) or 0 for row in measured) for key, _ in COLUMNS}
    old_total = ({key: sum(row.get(key) or 0 for row in older if not row.get('scripted_parallel'))
                  for key, _ in COLUMNS} if older else None)
    lines = ['| Lượt | ' + ' | '.join(title for _, title in COLUMNS) + ' |', '|---' * (len(COLUMNS) + 1) + '|']
    scripted = [row for row in rows if row.get('scripted_parallel')]
    for row in [*measured, {'turn': 'Tổng', **total}, *scripted]:
        old = old_total if row['turn'] == 'Tổng' else olds.get(row['turn'])
        lines.append(f"| {row['turn']} | " + ' | '.join(cell(row, old, key) for key, _ in COLUMNS) + ' |')
    return '\n'.join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--save', type=Path)
    parser.add_argument('--compare', type=Path)
    args = parser.parse_args()
    rows = measure()
    if args.save:
        args.save.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
    older = json.loads(args.compare.read_text(encoding='utf-8')) if args.compare else None
    print(table(rows, older))


if __name__ == '__main__':
    main()
