"""Offline quality gates and dependency planning for staged GraphRAG repairs."""
import json
import re
from pathlib import Path

import pandas as pd

from app.skill_runtime.student_qa.indexing.indexing_quality import ExtractionQualityError, validate_community_report


def invalid_report_ids(reports):
    bad = set()
    for _, row in reports.iterrows():
        try:
            validate_community_report(row['full_content_json'], 'stop')
            if any(not isinstance(row[key], str) or not row[key].strip() for key in ('title', 'summary')):
                raise ExtractionQualityError('community_empty_columns')
        except (ExtractionQualityError, KeyError, TypeError):
            bad.add(int(row['community']))
    return bad


def ancestor_closure(communities, selected):
    parents = {int(row.community): int(row.parent) for row in communities.itertuples() if pd.notna(row.parent)}
    selected = set(selected)
    queue = list(selected)
    while queue:
        parent = parents.get(queue.pop())
        if parent is not None and parent >= 0 and parent not in selected:
            selected.add(parent)
            queue.append(parent)
    return selected


def repair_plan(output, schema):
    output = Path(output)
    docs, chunks, entities, relationships, communities, reports = [pd.read_parquet(output / (name + '.parquet'))
        for name in ('documents', 'text_units', 'entities', 'relationships', 'communities', 'community_reports')]
    types = {name.upper() for name in schema['types']}
    labels = set(schema['relations'])
    affected_chunks = set(chunks.loc[chunks.entity_ids.map(len).eq(0), 'id'])
    for row in entities[~entities.type.str.upper().isin(types)].itertuples():
        affected_chunks.update(row.text_unit_ids)
    unlabeled = []
    for row in relationships.itertuples():
        if not set(re.findall(r'\[([A-Z_]+)\]', row.description)).intersection(labels):
            unlabeled.append(row.id)
            affected_chunks.update(row.text_unit_ids)
    affected_docs = set(chunks.loc[chunks.id.isin(affected_chunks), 'document_id'])
    bad = invalid_report_ids(reports)
    bad.update(int(value) for value in reports.loc[reports.id.duplicated(False), 'community'])
    bad.update(set(int(value) for value in communities.community) - set(int(value) for value in reports.community))
    selected = ancestor_closure(communities, bad)
    return {'documents': len(docs), 'affected_source_files': sorted(docs.loc[docs.id.isin(affected_docs), 'title']),
            'chunks_without_entities': int(chunks.entity_ids.map(len).eq(0).sum()),
            'invalid_entity_types': int((~entities.type.str.upper().isin(types)).sum()),
            'relationships_without_labels': len(unlabeled),
            'empty_or_invalid_communities': sorted(bad), 'report_repair_with_ancestors': sorted(selected),
            'reports_reusable': len(reports) - len(selected),
            'notes': ['Report-only repair keeps existing graph defects; it is not a full-quality index.',
                      'Full rebuild reuses valid extraction cache, may call API for invalid cache and all new community prompts.',
                      'Aggregated descriptions cannot be safely repaired by appending only selected documents.']}


def with_unique_report_ids(finalize):
    """GraphRAG hashes only full_content, so a parent and child community with the same
    members (same prompt, same cached report) share one id; add the community number."""
    import hashlib

    def wrapped(reports, communities):
        frame = finalize(reports, communities)
        frame['id'] = [hashlib.sha512(f'{community}\n{content}'.encode('utf-8')).hexdigest()
                       for community, content in zip(frame['community'], frame['full_content'])]
        return frame
    return wrapped


def unknown_relation_labels(text, labels):
    """Labels lead a description or a merged sentence; a mid-sentence "[TOEIC]" is source text."""
    return set(re.findall(r'(?:^|[\n.;]\s*)\[([A-Z_]+)\]', text)) - set(labels)


def audit_full(output, schema, expected_titles, vector_uri=None, report_only=False, include_reports=True,
               vector_size=None):
    """``vector_size`` (``vector_store.vector_size`` in settings.yaml) is required with ``vector_uri``: vectors of
    another embedding model must not pass."""
    if vector_uri and not vector_size:
        raise ValueError('vector_size is required to audit vectors.')
    output = Path(output)
    names = ('documents', 'text_units', 'entities', 'relationships', 'communities', 'community_reports')
    data = {name: pd.read_parquet(output / (name + '.parquet')) for name in names if include_reports or name != 'community_reports'}
    d, t, e, r, c = [data[name] for name in names[:5]]
    p = data.get('community_reports')
    types = {name.upper() for name in schema['types']}
    labels = set(schema['relations'])
    title_set, ids = set(e.title), {name: set(frame.id) for name, frame in data.items()}
    errors = {}
    def check(name, count):
        if count:
            errors[name] = int(count)
    check('missing_documents', len(set(expected_titles) - set(d.title)))
    check('unexpected_documents', len(set(d.title) - set(expected_titles)))
    check('empty_core_tables', sum(frame.empty for frame in data.values()))
    check('chunks_without_entities', int(t.entity_ids.map(len).eq(0).sum()))
    check('invalid_entity_types', int((~e.type.str.upper().isin(types)).sum()))
    check('duplicate_entity_titles', int(e.title.duplicated().sum()))
    check('dangling_edges', int((~r.source.isin(title_set) | ~r.target.isin(title_set)).sum()))
    check('self_edges', int(r.source.eq(r.target).sum()))
    check('empty_entity_descriptions', int(e.description.fillna('').str.strip().eq('').sum()))
    check('unlabeled_relationships', sum(not set(re.findall(r'\[([A-Z_]+)\]', text)).intersection(labels) for text in r.description))
    check('unknown_relation_labels', sum(bool(unknown_relation_labels(text, labels)) for text in r.description))
    check('invalid_chunk_documents', int((~t.document_id.isin(ids['documents'])).sum()))
    for name, frame in [('entity', e), ('relationship', r)]:
        check('invalid_text_unit_refs_' + name, sum(sum(ref not in ids['text_units'] for ref in values) for values in frame.text_unit_ids))
    for column, table in [('entity_ids', 'entities'), ('relationship_ids', 'relationships')]:
        check('invalid_' + column, sum(sum(ref not in ids[table] for ref in values) for values in t[column]))
        check('invalid_community_' + column, sum(sum(ref not in ids[table] for ref in values) for values in c[column]))
    bad_reports = invalid_report_ids(p) if include_reports else set()
    if include_reports:
        check('invalid_reports', len(bad_reports))
        check('missing_reports', len(set(c.community) - set(p.community)))
        check('unexpected_reports', len(set(p.community) - set(c.community)))
    for name, frame in data.items():
        check('duplicate_ids_' + name, frame.id.duplicated().sum())
    vectors = {}
    if vector_uri and include_reports:
        import lancedb
        import numpy as np
        store = lancedb.connect(str(vector_uri))
        for name, expected in [('entity_description', ids['entities']), ('text_unit_text', ids['text_units']), ('community_full_content', ids['community_reports'])]:
            try:
                arrow = store.open_table(name).to_arrow()
                values = np.asarray(arrow['vector'].to_pylist(), dtype=np.float32)
                keys = arrow['id'].to_pylist()
                ok = bool(len(keys) and values.ndim == 2 and values.shape[1] == vector_size and np.isfinite(values).all()
                          and (np.linalg.norm(values, axis=1) > 0).all() and set(keys) == expected and len(set(keys)) == len(keys))
            except Exception:
                ok = False
            vectors[name] = ok
            check('invalid_vectors_' + name, not ok)
    report_errors = {key: value for key, value in errors.items() if 'reports' in key or key == 'invalid_vectors_community_full_content'}
    return {'passed': not errors, 'stage_passed': not (report_errors if report_only else errors),
            'errors': errors, 'invalid_communities': sorted(bad_reports), 'vectors': vectors,
            'scope': 'graph' if not include_reports else ('reports_only' if report_only else 'full'),
            'ready_to_activate': not errors and bool(vector_uri) and include_reports}
