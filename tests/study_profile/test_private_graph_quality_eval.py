"""Fifty isolated cases for personal graph identity, evidence and scheduling."""

import json
import sqlite3
from pathlib import Path
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from mcp_servers.services.study_profile import private_graph as graph
from mcp_servers.services.study_profile import profile_query
from app.skill_runtime.study_profile import profile_delete
from mcp_servers.services.study_profile import course_checks
from mcp_servers.services.study_profile import schedule_times
from scripts.migrate_private_graph import inspect_database, migrate


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(graph, 'DB_PATH', tmp_path / 'graph.sqlite3')
    return graph.DB_PATH


@pytest.mark.parametrize('raw', [
    'MI1110', 'mi1110', ' Mi1110 ', 'MI 1110', 'mi-1110', 'MI - 1110',
    'm i 1 1 1 0', '\tmi1110\n', 'Mi--1110', 'mi  -  1110',
])
def test_ten_code_spellings_use_one_course_node(db, raw):
    graph.parse_and_index_document({'facts': [{'code': raw, 'credits': 3, 'prerequisites': []}]})
    graph.parse_and_index_document({'facts': [{'code': 'MI1110', 'credits': 3, 'prerequisites': []}]})
    assert graph.node('course:' + raw)['id'] == 'course:MI1110'
    with graph.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM nodes WHERE id LIKE 'course:%'").fetchone()[0] == 1


@pytest.mark.parametrize(('rules', 'results', 'expected'), [
    ([], {}, 'met'),
    (['A1'], {'A1': True}, 'met'),
    (['A1'], {'A1': False}, 'not_met'),
    (['A1'], {'A1': None}, 'insufficient_data'),
    (['A1', 'B1'], {'A1': True, 'B1': True}, 'met'),
    (['A1', 'B1'], {'A1': True, 'B1': False}, 'not_met'),
    (['A1', 'B1'], {'A1': True, 'B1': None}, 'insufficient_data'),
    ([['A1', 'B1']], {'A1': False, 'B1': True}, 'met'),
    ([['A1', 'B1']], {'A1': False, 'B1': False}, 'not_met'),
    ([['A1', 'B1']], {'A1': False, 'B1': None}, 'insufficient_data'),
])
def test_ten_prerequisite_truth_cases(db, rules, results, expected):
    target = {'code': 'TARGET', 'credits': 3}
    target['prerequisite_groups' if rules and isinstance(rules[0], list) else 'prerequisites'] = rules
    facts = [target, *[{'code': code, 'passed': passed} for code, passed in results.items()]]
    graph.parse_and_index_document({'facts': facts, 'semester': '20261', 'used_credits': 0, 'credit_limit': 24})
    result = course_checks.academic_check([{'course_code': 'target'}], '20261')
    assert result['status'] == expected
    assert bool(result['missing']) == (expected == 'insufficient_data')


@pytest.mark.parametrize(('start', 'end', 'semester', 'week_start', 'week_end', 'overlap'), [
    ('09:00:00', '10:00:00', '20261', None, None, False),
    ('07:00:00', '08:00:00', '20261', None, None, False),
    ('08:30:00', '09:30:00', '20261', None, None, True),
    ('08:59:00', '09:01:00', '20261', None, None, True),
    ('08:00:00', '09:00:00', '20262', None, None, False),
    ('08:00:00', '09:00:00', '20261', None, None, True),
    ('08:00:00', '09:00:00', '20261', '2026-11-01', '2026-11-30', False),
    ('08:00:00', '09:00:00', '20261', '2026-10-01', '2026-10-31', True),
])
def test_eight_half_open_schedule_boundaries(db, start, end, semester, week_start, week_end, overlap):
    base = {'id': str(uuid4()), 'title': 'Lớp A', 'day': '2026-10-26', 'start': '08:00:00',
            'end': '09:00:00', 'semester': '20261', 'class_code': 'CL01', 'reminder_minutes': 15}
    graph.index_event(base, 'user-confirmed')
    candidate = {**base, 'id': str(uuid4()), 'title': 'Lớp B', 'start': start, 'end': end,
                 'semester': semester}
    if week_start:
        candidate.update(week_start=week_start, week_end=week_end)
    assert bool(graph.detect_schedule_conflict([candidate])) is overlap


@pytest.mark.parametrize(('grade', 'minimum', 'expected'), [
    ('F', 'D', 'not_met'), ('D', 'C', 'not_met'), ('C', 'C', 'met'),
    ('B', 'C', 'met'), ('A', 'A', 'met'), (None, 'C', 'insufficient_data'),
])
def test_six_grade_boundaries(db, grade, minimum, expected):
    graph.parse_and_index_document({'facts': [
        {'code': 'PRE1', 'grade': grade},
        {'code': 'TARGET', 'credits': 3, 'prerequisites': ['PRE1'], 'minimum_grade': minimum}],
        'semester': '20261', 'used_credits': 0, 'credit_limit': 24})
    assert course_checks.academic_check([{'course_code': 'TARGET'}], '20261')['status'] == expected


@pytest.mark.parametrize(('old', 'new'), [
    ({'credits': 3}, {'credits': 4}),
    ({'passed': False}, {'passed': True}),
    ({'grade': 'F'}, {'grade': 'D'}),
    ({'prerequisites': ['A1']}, {'prerequisites': ['B1']}),
    ({'equivalents': ['A1']}, {'equivalents': ['B1']}),
    ({'title': 'Môn cũ'}, {'title': 'Môn mới'}),
])
def test_six_conflicts_require_explicit_replacement_and_keep_history(db, old, new):
    graph.parse_and_index_document({'facts': [{'code': 'TARGET', **old}]})
    before = graph.node('course:TARGET')['data']
    with pytest.raises(graph.FactConflict):
        graph.parse_and_index_document({'facts': [{'code': 'target', **new}]})
    assert graph.node('course:TARGET')['data'] == before
    graph.parse_and_index_document({'facts': [{'code': 'target', **new}]}, replace_conflicts=True)
    with graph.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM node_history WHERE node_id='course:TARGET'").fetchone()[0] >= 1


@pytest.mark.parametrize('raw', ['cl01', 'CL-01', ' C L 0 1 ', 'Cl--01', 'CL01'])
def test_five_class_spellings_are_one_node_per_semester(db, raw):
    event = {'id': str(uuid4()), 'title': 'Lớp', 'day': '2026-10-26', 'start': '08:00:00',
             'end': '09:00:00', 'semester': '20261', 'class_code': raw, 'course_code': 'mi-1110'}
    graph.index_event(event, 'user-confirmed')
    assert graph.node('class:20261:' + raw)['id'] == 'class:20261:CL01'
    assert graph.node('class:20261:CL01')['data']['course_code'] == 'MI1110'


@pytest.mark.parametrize('has_room', [False, True])
def test_two_delete_cases_leave_no_dangling_edges(db, has_room):
    event = {'id': str(uuid4()), 'title': 'Họp', 'day': '2026-10-26', 'start': '08:00:00',
             'end': '09:00:00', 'room': 'D3' if has_room else ''}
    graph.index_event(event, 'user-confirmed')
    graph.remove_event(event['id'])
    with graph.connection() as conn:
        assert conn.execute('SELECT COUNT(*) FROM edges e LEFT JOIN nodes a ON a.id=e.src '
                            'LEFT JOIN nodes b ON b.id=e.dst WHERE a.id IS NULL OR b.id IS NULL').fetchone()[0] == 0


@pytest.mark.parametrize(('second_data', 'applied'), [
    ({'code': 'MI1110', 'credits': 3}, True),
    ({'code': 'MI1110', 'credits': 4}, False),
    ({'code': 'mi-1110', 'credits': 3}, True),
])
def test_three_legacy_migration_cases(tmp_path, second_data, applied):
    path = tmp_path / 'legacy.sqlite3'
    conn = sqlite3.connect(path)
    conn.execute('CREATE TABLE nodes (id TEXT PRIMARY KEY, kind TEXT, label TEXT, data TEXT, source TEXT)')
    conn.execute('CREATE TABLE edges (src TEXT, relation TEXT, dst TEXT, source TEXT, PRIMARY KEY(src,relation,dst))')
    conn.execute('INSERT INTO nodes VALUES (?,?,?,?,?)', ('course:mi-1110', 'Môn học', 'MI1110', json.dumps({'code': 'mi-1110', 'credits': 3}), 'user-confirmed'))
    conn.execute('INSERT INTO nodes VALUES (?,?,?,?,?)', ('course:MI1110', 'Môn học', 'MI1110', json.dumps(second_data), 'user-confirmed'))
    conn.commit()
    conn.row_factory = sqlite3.Row
    _, before = inspect_database(conn)
    conn.close()
    assert len(before['duplicate_groups']) == 1
    result = migrate(path)
    assert result['applied'] is applied
    assert Path(result['backup']).exists()
    conn = sqlite3.connect(path)
    count = conn.execute('SELECT COUNT(*) FROM nodes').fetchone()[0]
    conn.close()
    assert count == (1 if applied else 2)


@pytest.mark.parametrize('broken', [
    {'id': 'bad', 'title': 'Thiếu giờ', 'day': '2026-10-26', 'start': '08:00:00'},
    {'id': 'bad', 'title': 'Thiếu ngày', 'start': '08:00:00', 'end': '09:00:00'},
])
def test_missing_schedule_data_is_not_reported_free(db, broken):
    result = graph.check_schedule_conflicts([broken])
    assert result['status'] == 'insufficient_data' and result['missing']


@pytest.mark.parametrize(('other_start', 'warning'), [('08:00:00', True), ('08:01:00', False)])
def test_deadline_is_point_warning_only(db, other_start, warning):
    deadline = {'id': 'deadline', 'title': 'Nộp bài', 'day': '2026-10-26', 'start': '08:00:00',
                'end': '08:30:00', 'event_kind': 'deadline'}
    graph.index_event(deadline, 'user-confirmed')
    proposed = {'id': 'appointment', 'title': 'Họp', 'day': '2026-10-26', 'start': other_start,
                'end': '09:00:00'}
    result = graph.check_schedule_conflicts([proposed])
    assert result['status'] == 'clear'
    assert bool(result['warnings']) is warning


def test_equivalent_course_satisfies_explicit_prerequisite(db):
    graph.parse_and_index_document({'facts': [
        {'code': 'PRE1', 'equivalents': ['ALT1']}, {'code': 'ALT1', 'passed': True},
        {'code': 'TARGET', 'credits': 3, 'prerequisites': ['PRE1']}],
        'semester': '20261', 'used_credits': 0, 'credit_limit': 24})
    assert course_checks.academic_check([{'course_code': 'TARGET'}], '20261')['status'] == 'met'


def test_reverse_equivalent_course_is_also_accepted(db):
    graph.parse_and_index_document({'facts': [
        {'code': 'PRE1'}, {'code': 'ALT1', 'passed': True, 'equivalents': ['PRE1']},
        {'code': 'TARGET', 'credits': 3, 'prerequisites': ['PRE1']}],
        'semester': '20261', 'used_credits': 0, 'credit_limit': 24})
    assert course_checks.academic_check([{'course_code': 'TARGET'}], '20261')['status'] == 'met'


def test_transitive_prerequisite_is_not_invented(db):
    graph.parse_and_index_document({'facts': [
        {'code': 'A1', 'passed': True, 'prerequisites': ['B1']}, {'code': 'B1', 'passed': False},
        {'code': 'TARGET', 'credits': 3, 'prerequisites': ['A1']}],
        'semester': '20261', 'used_credits': 0, 'credit_limit': 24})
    assert course_checks.academic_check([{'course_code': 'TARGET'}], '20261')['status'] == 'met'


def test_import_origin_and_user_source_stay_distinct(db):
    graph.parse_and_index_document({'facts': [{'code': 'IT1110', 'passed': True}]}, origin='file-or-image')
    row = graph.node('course:IT1110')
    assert row['source'] == 'user-confirmed'
    assert row['data']['__field_origins']['passed'] == 'file-or-image'
    assert row['data']['__field_sources']['passed'] == 'user-confirmed'


def test_remove_course_requires_confirmation_and_preserves_unrelated_course(db):
    graph.parse_and_index_document({'facts': [{'code': 'A1', 'credits': 3}, {'code': 'B1', 'credits': 2}]})
    with pytest.raises(graph.FactConflict):
        profile_delete.remove_course('a-1')
    assert graph.node('course:A1')
    profile_delete.remove_course('a-1', confirm_multiple=True)
    assert graph.node('course:A1') is None and graph.node('course:B1') is not None
    with graph.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM node_history WHERE node_id='course:A1'").fetchone()[0] == 1


@pytest.mark.parametrize('semester', ['20261', '20262'])
def test_remove_class_only_touches_selected_semester(db, semester):
    for term in ('20261', '20262'):
        graph.index_event({'id': term, 'title': 'Lớp', 'day': '2026-10-26', 'start': '08:00:00',
                           'end': '09:00:00', 'class_code': 'CL01', 'semester': term}, 'user-confirmed')
    with pytest.raises(graph.FactConflict):
        profile_delete.remove_class('cl-01', semester)
    profile_delete.remove_class('cl-01', semester, confirm_multiple=True)
    assert graph.node('class:' + semester + ':CL01') is None
    other = '20262' if semester == '20261' else '20261'
    assert graph.node('class:' + other + ':CL01') is not None


def test_grade_and_passed_conflict_does_not_claim_met(db):
    graph.parse_and_index_document({'facts': [{'code': 'PRE1', 'grade': 'F'},
                                               {'code': 'TARGET', 'credits': 3, 'prerequisites': ['PRE1']}],
                                    'semester': '20261', 'used_credits': 0, 'credit_limit': 24})
    with pytest.raises(graph.FactConflict):
        graph.parse_and_index_document({'facts': [{'code': 'PRE1', 'passed': True}]})
    assert course_checks.academic_check([{'course_code': 'TARGET'}], '20261')['status'] == 'not_met'
    graph.parse_and_index_document({'facts': [{'code': 'PRE1', 'passed': True}]}, replace_conflicts=True)
    assert graph.node('course:PRE1')['data'].get('grade') is None


def test_migration_refuses_orphan_edge_and_preserves_original(tmp_path):
    path = tmp_path / 'legacy.sqlite3'
    conn = sqlite3.connect(path)
    conn.execute('CREATE TABLE nodes (id TEXT PRIMARY KEY, kind TEXT, label TEXT, data TEXT, source TEXT)')
    conn.execute('CREATE TABLE edges (src TEXT, relation TEXT, dst TEXT, source TEXT, PRIMARY KEY(src,relation,dst))')
    conn.execute('INSERT INTO edges VALUES (?,?,?,?)', ('course:A1', 'TIÊN_QUYẾT_CỦA', 'course:B1', 'derived'))
    conn.commit()
    conn.close()
    result = migrate(path)
    assert result['applied'] is False and result['orphan_edges']
    conn = sqlite3.connect(path)
    assert conn.execute('SELECT COUNT(*) FROM edges').fetchone()[0] == 1
    conn.close()


def test_query_course_returns_relevant_prerequisite_neighbor(db):
    graph.parse_and_index_document({'facts': [{'code': 'IT1110', 'prerequisites': ['MI1110']}]})
    result = profile_query.query_local_graph('it-1110')
    ids = {row['id'] for row in result['nodes']}
    assert {'course:IT1110', 'course:MI1110'} <= ids
    assert any(edge['relation'] == 'TIÊN_QUYẾT_CỦA' for edge in result['edges'])


def test_schedule_conflict_reuses_one_occurrence_scan_per_event(db):
    existing = [{'id': str(index), 'title': str(index), 'day': '2026-10-26',
                 'start': '08:00:00', 'end': '09:00:00'} for index in range(20)]
    proposed = {'id': 'proposed', 'title': 'Mới', 'day': '2026-10-26',
                'start': '08:30:00', 'end': '09:30:00'}
    # occurrences is looked up in private_graph (new events) and in schedule_times (saved ones, through
    # readable_occurrences): one mock in both places counts every scan.
    occurrences = MagicMock(wraps=schedule_times.occurrences)
    with patch.object(graph, 'schedule', return_value=existing) as schedule, patch.object(graph, 'occurrences', occurrences), \
            patch.object(schedule_times, 'occurrences', occurrences):
        graph.detect_schedule_conflict([proposed])
    schedule.assert_called_once()
    assert occurrences.call_count == len(existing) + 1


@pytest.mark.parametrize(('score', 'expected'), [
    ('3.999', 'not_met'), ('4.000', 'met'), ('4.001', 'met'), (None, 'insufficient_data'),
])
def test_exact_numeric_minimum_score(db, score, expected):
    graph.parse_and_index_document({'facts': [
        {'code': 'PRE1', 'score': score},
        {'code': 'TARGET', 'credits': 3, 'prerequisites': ['PRE1'], 'minimum_score': '4.000'}],
        'semester': '20261', 'used_credits': '0.0', 'credit_limit': '24.0'})
    assert course_checks.academic_check([{'course_code': 'TARGET'}], '20261')['status'] == expected


def test_decimal_credits_sum_exactly_at_limit(db):
    graph.parse_and_index_document({'facts': [
        {'code': 'A1', 'credits': '0.1', 'prerequisites': []},
        {'code': 'B1', 'credits': '0.2', 'prerequisites': []}],
        'semester': '20261', 'used_credits': '0', 'credit_limit': '0.3'})
    result = course_checks.academic_check([{'course_code': 'A1'}, {'course_code': 'B1'}], '20261')
    assert result['status'] == 'met'
    assert not result['failures']


def test_equivalent_numeric_spelling_does_not_raise_conflict(db):
    graph.parse_and_index_document({'facts': [{'code': 'A1', 'credits': 3}]})
    graph.parse_and_index_document({'facts': [{'code': 'a-1', 'credits': '3.0'}]})
    assert graph.node('course:A1')['data']['credits'] == '3.0'
