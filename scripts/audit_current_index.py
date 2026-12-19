"""Offline structural/vector audit. Reads the index; writes reports only. No API calls."""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.skill_runtime.student_qa.indexing.indexing_quality import ExtractionQualityError, validate_records, validate_relation_labels


def refs(value):
    return list(value) if value is not None else []


def main():
    root = ROOT / 'output'
    names = ['documents', 'text_units', 'entities', 'relationships', 'communities', 'community_reports']
    tables = {name: pd.read_parquet(root / (name + '.parquet')) for name in names}
    docs, chunks, entities, relationships, communities, reports = [tables[name] for name in names]
    schema = json.loads((ROOT / 'config/entity_schema.json').read_text(encoding='utf-8'))
    allowed_types = {name.upper() for name in schema['types']}
    allowed_labels = set(schema['relations'])
    doc_ids, chunk_ids, entity_ids, rel_ids, titles = map(set, (docs.id, chunks.id, entities.id, relationships.id, entities.title))
    current_files = {path.name: path.read_text(encoding='utf-8') for path in (ROOT / 'input').glob('*.md')}
    uncovered = chunks[chunks.entity_ids.map(len).eq(0)].merge(docs[['id', 'title']], left_on='document_id', right_on='id', suffixes=('', '_doc'))
    missing_types = entities[~entities.type.str.upper().isin(allowed_types)]
    bad_labels, missing_labels = [], []
    for row in relationships.itertuples():
        labels = re.findall(r'\[([A-Z_]+)\]', row.description)
        if not labels or not set(labels).intersection(allowed_labels):
            missing_labels.append(row.id)
        if set(labels) - allowed_labels:
            bad_labels.append({'id': row.id, 'source': row.source, 'target': row.target, 'labels': sorted(set(labels) - allowed_labels)})
    shape = {
        'rows': {name: len(frame) for name, frame in tables.items()},
        'input_files': len(current_files),
        'missing_input_documents': sorted(set(current_files) - set(docs.title)),
        'unexpected_documents': sorted(set(docs.title) - set(current_files)),
        'source_content_mismatch': [row.title for row in docs.itertuples() if row.title in current_files and row.text.strip() != current_files[row.title].strip()],
        'chunks_without_entities': len(uncovered),
        'documents_without_entities': sorted(set(uncovered.title)),
        'chunks_without_relationships': int(chunks.relationship_ids.map(len).eq(0).sum()),
        'entity_coverage_percent': round(100 * (len(chunks) - len(uncovered)) / max(1, len(chunks)), 2),
        'duplicate_ids': {name: int(frame.id.duplicated().sum()) for name, frame in tables.items()},
        'duplicate_entity_titles': int(entities.title.duplicated().sum()),
        'empty_entity_descriptions': int(entities.description.fillna('').str.strip().eq('').sum()),
        'empty_relationship_descriptions': int(relationships.description.fillna('').str.strip().eq('').sum()),
        'invalid_entity_types': missing_types[['id', 'title', 'type']].to_dict('records'),
        'entity_types': dict(Counter(entities.type)),
        'self_edges': int(relationships.source.eq(relationships.target).sum()),
        'dangling_edges': int((~relationships.source.isin(titles) | ~relationships.target.isin(titles)).sum()),
        'invalid_document_refs': int((~chunks.document_id.isin(doc_ids)).sum()),
        'invalid_chunk_refs': sum(sum(item not in chunk_ids for item in refs(value)) for frame in (entities, relationships) for value in frame.text_unit_ids),
        'invalid_entity_refs': sum(sum(item not in entity_ids for item in refs(value)) for value in chunks.entity_ids),
        'invalid_relationship_refs': sum(sum(item not in rel_ids for item in refs(value)) for value in chunks.relationship_ids),
        'repeated_entity_chunk_refs': sum(len(refs(value)) - len(set(refs(value))) for value in entities.text_unit_ids),
        'relationships_without_allowed_label': len(missing_labels),
        'unknown_relation_labels': bad_labels,
        'token_min': int(chunks.n_tokens.min()), 'token_max': int(chunks.n_tokens.max()),
        'token_mean': round(float(chunks.n_tokens.mean()), 2),
    }
    chunks_map = chunks.set_index('id')
    document_titles = dict(zip(docs.id, docs.title))
    def source_files(values):
        return sorted({document_titles[chunks_map.loc[item, 'document_id']] for item in refs(values) if item in chunk_ids})
    examples = []
    for row in missing_types.itertuples():
        examples.append({'kind': 'invalid_entity_type', 'title': row.title, 'type': row.type, 'sources': source_files(row.text_unit_ids)})
    for row in relationships[relationships.id.isin(missing_labels)].head(5).itertuples():
        examples.append({'kind': 'relationship_without_allowed_label', 'source': row.source, 'target': row.target,
                         'description': row.description[:1000], 'sources': source_files(row.text_unit_ids)})
    # Accent-only aliases are review candidates, not automatic merges.
    aliases = defaultdict(list)
    for title in titles:
        key = ''.join(char for char in unicodedata.normalize('NFD', title.casefold().replace('đ', 'd')) if unicodedata.category(char) != 'Mn')
        aliases[re.sub(r'\W+', ' ', key).strip()].append(title)
    shape['normalized_alias_candidates'] = [sorted(group) for group in aliases.values() if len(group) > 1]

    import lancedb
    settings = yaml.safe_load((ROOT / 'settings.yaml').read_text(encoding='utf-8'))
    store = lancedb.connect(str(ROOT / settings['vector_store']['db_uri']))
    vectors = {}
    for name, expected in [('entity_description', entity_ids), ('text_unit_text', chunk_ids), ('community_full_content', set(reports.id))]:
        table = store.open_table(name)
        arrow = table.to_arrow()
        ids = arrow['id'].to_pylist()
        matrix = np.asarray(arrow['vector'].to_pylist(), dtype=np.float32)
        norms = np.linalg.norm(matrix, axis=1)
        hashes = [hashlib.sha256(row.tobytes()).hexdigest() for row in matrix]
        vectors[name] = {'rows': len(ids), 'dimensions': matrix.shape[1],
                         'missing_ids': len(expected - set(ids)), 'unexpected_ids': len(set(ids) - expected),
                         'duplicate_ids': len(ids) - len(set(ids)), 'nonfinite_vectors': int((~np.isfinite(matrix).all(axis=1)).sum()),
                         'zero_vectors': int((norms == 0).sum()), 'identical_vector_duplicates': len(hashes) - len(set(hashes)),
                         'norm_min': float(norms.min()), 'norm_max': float(norms.max())}
    cache_audit = Counter()
    cache_examples = []
    for path in (ROOT / 'cache/extract_graph').glob('*'):
        if not path.is_file():
            continue
        value = json.loads(path.read_text(encoding='utf-8'))['result']['response']
        if value.get('model') != 'qwen3.8-max':
            continue
        choice = value['choices'][0]
        content = choice['message'].get('content') or ''
        finish = choice.get('finish_reason')
        cache_audit['responses'] += 1
        cache_audit['finish_' + str(finish)] += 1
        if content.strip() in {'<|COMPLETE|>', '##<|COMPLETE|>', '##\n<|COMPLETE|>'}:
            cache_audit['explicit_empty_response'] += 1
            continue
        try:
            validate_records(content, finish, list(schema['types']))
            validate_relation_labels(content, allowed_labels)
        except ExtractionQualityError as exc:
            cache_audit['strict_' + str(exc)] += 1
            if len(cache_examples) < 10:
                cache_examples.append({'cache_file': path.name, 'reason': str(exc)})
        else:
            cache_audit['strict_pass'] += 1
    community_stats = {
        'reports_missing_for_community': len(set(communities.community) - set(reports.community)),
        'empty_summary': int(reports.summary.fillna('').str.strip().eq('').sum()),
        'empty_title': int(reports.title.fillna('').str.strip().eq('').sum()),
        'empty_full_content': int(reports.full_content.fillna('').str.strip().eq('').sum()),
        'empty_summary_details': reports[reports.summary.fillna('').str.strip().eq('')][['community', 'level', 'title']].merge(
            communities[['community', 'size']], on='community', how='left').to_dict('records'),
        'invalid_entity_refs': sum(sum(item not in entity_ids for item in refs(value)) for value in communities.entity_ids),
        'invalid_relationship_refs': sum(sum(item not in rel_ids for item in refs(value)) for value in communities.relationship_ids),
    }
    result = {'scope': 'offline audit; no API calls; no semantic accuracy score',
              'structure': shape, 'vectors': vectors, 'communities': community_stats,
              'qwen_extraction_cache': dict(cache_audit), 'cache_review_examples': cache_examples,
              'review_examples': examples,
              'runtime_seconds': json.loads((root / 'stats.json').read_text(encoding='utf-8'))['total_runtime']}
    dest = ROOT / 'reports/current_index_audit.json'
    dest.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    coverage = chunks[['id', 'document_id', 'n_tokens']].copy()
    coverage['entities'] = chunks.entity_ids.map(len)
    coverage['relationships'] = chunks.relationship_ids.map(len)
    coverage['document'] = coverage.document_id.map(document_titles)
    coverage.to_csv(ROOT / 'reports/current_index_coverage.csv', index=False, encoding='utf-8-sig')
    print(json.dumps({'structure': shape, 'vectors': vectors, 'communities': community_stats,
                      'qwen_extraction_cache': dict(cache_audit), 'report': str(dest)}, ensure_ascii=True))


if __name__ == '__main__':
    main()
