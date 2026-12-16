"""Report canonical-ID duplicates; optionally migrate one SQLite copy with backup.

Report mode is read-only. Apply mode creates a SQLite backup beside the input
before changing it and refuses to merge contradictory values.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mcp_servers.services.study_profile.private_graph import NUMERIC_FIELDS, canonical_node_id, same_fact_value


def canonical_data(node_id, data):
    data = dict(data)
    for key in ('code', 'course_code', 'class_code', 'semester'):
        if data.get(key):
            data[key] = canonical_node_id('course:' + str(data[key])).split(':', 1)[1]
    if data.get('prerequisites') is not None:
        data['prerequisites'] = [canonical_node_id('course:' + str(item)).split(':', 1)[1] for item in data['prerequisites']]
    if data.get('prerequisite_groups') is not None:
        data['prerequisite_groups'] = [[canonical_node_id('course:' + str(item)).split(':', 1)[1] for item in group] for group in data['prerequisite_groups']]
    for key in NUMERIC_FIELDS:
        if data.get(key) is not None:
            data[key] = str(Decimal(str(data[key])))
    return data


def inspect_database(conn):
    groups = defaultdict(list)
    invalid = []
    for row in conn.execute('SELECT id, kind, label, data, source FROM nodes'):
        try:
            groups[canonical_node_id(row['id'])].append(dict(row))
        except ValueError:
            invalid.append(row['id'])
    duplicates = {key: [row['id'] for row in rows] for key, rows in groups.items() if len(rows) > 1}
    conflicts = []
    for key, rows in groups.items():
        fields = {}
        for row in rows:
            try:
                normalized = canonical_data(key, json.loads(row['data']))
            except (ValueError, TypeError, json.JSONDecodeError):
                invalid.append(row['id'])
                continue
            for name, value in normalized.items():
                if name.startswith('__') or value is None:
                    continue
                if name in fields and not same_fact_value(name, fields[name], value):
                    conflicts.append({'canonical_id': key, 'field': name})
                fields[name] = value
    orphans = [dict(row) for row in conn.execute(
        'SELECT src, relation, dst FROM edges e LEFT JOIN nodes a ON a.id=e.src '
        'LEFT JOIN nodes b ON b.id=e.dst WHERE a.id IS NULL OR b.id IS NULL')]
    return groups, {'nodes': sum(map(len, groups.values())), 'duplicate_groups': duplicates,
                    'conflicts': conflicts, 'invalid_ids': invalid, 'orphan_edges': orphans}


def migrate(path):
    path = path.resolve()
    backup = path.with_name(path.name + '.backup-' + datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ'))
    source = sqlite3.connect(path)
    target = sqlite3.connect(backup)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        groups, report = inspect_database(conn)
        if report['conflicts'] or report['invalid_ids'] or report['orphan_edges']:
            return {'applied': False, 'backup': str(backup), **report}
        old_edges = [dict(row) for row in conn.execute('SELECT * FROM edges')]
        now = datetime.now(UTC).isoformat()
        conn.execute('PRAGMA foreign_keys=OFF')
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('CREATE TABLE IF NOT EXISTS node_history (version_id INTEGER PRIMARY KEY, node_id TEXT NOT NULL, '
                     'kind TEXT, label TEXT, data TEXT NOT NULL, source TEXT NOT NULL, superseded_at TEXT NOT NULL)')
        conn.execute('DELETE FROM edges')
        conn.execute('DELETE FROM nodes')
        for canonical_id, rows in groups.items():
            merged = {}
            field_sources = {}
            field_origins = {}
            for row in rows:
                data = canonical_data(canonical_id, json.loads(row['data']))
                for key, value in data.items():
                    if key.startswith('__') or value is None:
                        continue
                    merged[key] = value
                    field_sources[key] = data.get('__field_sources', {}).get(key, row['source'])
                    field_origins[key] = data.get('__field_origins', {}).get(key, 'legacy-unknown')
                if len(rows) > 1 or row['id'] != canonical_id:
                    conn.execute('INSERT INTO node_history (node_id, kind, label, data, source, superseded_at) VALUES (?,?,?,?,?,?)',
                                 (row['id'], row['kind'], row['label'], row['data'], row['source'], now))
            merged['__field_sources'] = field_sources
            merged['__field_origins'] = field_origins
            merged['__recorded_at'] = json.loads(rows[0]['data']).get('__recorded_at')
            merged['__effective_status'] = 'active'
            source = rows[0]['source'] if all(row['source'] == rows[0]['source'] for row in rows) else 'mixed'
            conn.execute('INSERT INTO nodes VALUES (?,?,?,?,?)',
                         (canonical_id, rows[0]['kind'], rows[0]['label'], json.dumps(merged, ensure_ascii=False), source))
        conn.execute('DROP TABLE edges')
        conn.execute('CREATE TABLE edges (src TEXT REFERENCES nodes(id) ON DELETE CASCADE, relation TEXT, '
                     'dst TEXT REFERENCES nodes(id) ON DELETE CASCADE, source TEXT, '
                     "recorded_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')), "
                     "effective_status TEXT NOT NULL DEFAULT 'active', PRIMARY KEY(src, relation, dst))")
        for row in old_edges:
            if row.get('recorded_at'):
                conn.execute('INSERT OR IGNORE INTO edges (src, relation, dst, source, recorded_at, effective_status) VALUES (?,?,?,?,?,?)',
                             (canonical_node_id(row['src']), row['relation'], canonical_node_id(row['dst']), row['source'], row['recorded_at'], row.get('effective_status', 'active')))
            else:
                conn.execute('INSERT OR IGNORE INTO edges (src, relation, dst, source, recorded_at) VALUES (?,?,?,?,NULL)',
                             (canonical_node_id(row['src']), row['relation'], canonical_node_id(row['dst']), row['source']))
        conn.execute('CREATE INDEX IF NOT EXISTS idx_nodes_kind ON nodes(kind)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_edges_relation_dst ON edges(relation, dst)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_edges_relation_src ON edges(relation, src)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_node_history_node ON node_history(node_id)')
        if list(conn.execute('PRAGMA foreign_key_check')):
            raise ValueError('Foreign key check failed; migration rolled back.')
        conn.commit()
        return {'applied': True, 'backup': str(backup), **report}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    parser.add_argument('--apply', action='store_true', help='Back up, then migrate this database')
    args = parser.parse_args()
    if not args.database.is_file():
        parser.error('Database file does not exist')
    if args.apply:
        report = migrate(args.database)
    else:
        conn = sqlite3.connect('file:' + args.database.resolve().as_posix() + '?mode=ro', uri=True)
        conn.row_factory = sqlite3.Row
        try:
            _, report = inspect_database(conn)
        finally:
            conn.close()
        report = {'applied': False, **report}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not (report['conflicts'] or report['invalid_ids'] or report['orphan_edges']) else 2


if __name__ == '__main__':
    raise SystemExit(main())
