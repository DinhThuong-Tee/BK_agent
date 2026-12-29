"""Evidence-labelled private graph for academic facts and combined schedules.

The registration check is in course_checks.py and the occurrence arithmetic in schedule_times.py; code here calls
the latter by plain name, so a test patches ``private_graph.occurrences`` to change what the conflict check sees.
"""
import json
import sqlite3
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation

from app.core.sqlite_db import open_db
from app.core.codes import normalize_code
from app.core.clock import LOCAL_TZ, LOCAL_UTC_OFFSET
from app.core.paths import HOME
from mcp_servers.core import owner_data
from mcp_servers.services.study_profile.schedule_times import (ScheduleDataMissing, occurrences, readable_occurrences,
                                                       takes_no_time)

DB_PATH = HOME / "data" / "private_graph.sqlite3"
from app.core.timeutil import PERIODS  # re-exported: tests read private_graph.PERIODS


class FactConflict(ValueError):
    """A confirmed fact differs from an existing value and needs a choice."""


class RequestConflict(FactConflict):
    """The request itself is inconsistent (or repeats a stored class meeting): replacing the stored value
    would not help, so the student corrects the request instead of confirming a replacement (review F099)."""


NUMERIC_FIELDS = {'credits', 'used_credits', 'credit_limit', 'score', 'minimum_score'}


def same_fact_value(key, left, right):
    if key in NUMERIC_FIELDS:
        try:
            return Decimal(str(left)) == Decimal(str(right))
        except InvalidOperation:
            return False
    return left == right


def canonical_node_id(node_id):
    prefix, separator, suffix = node_id.partition(':')
    if not separator:
        return node_id
    if prefix in {'course', 'code', 'credits', 'prerequisite', 'semester'}:
        return prefix + ':' + normalize_code(suffix)
    if prefix in {'class', 'enrollment'}:
        parts = suffix.split(':', 1)
        if len(parts) == 2:
            return prefix + ':' + normalize_code(parts[0]) + ':' + normalize_code(parts[1])
        return prefix + ':' + normalize_code(suffix)
    return node_id


GRAPH_MIGRATIONS = [  # how they run, and the rules for a new one: app/core/sqlite_db.py
    (1, "nodes_edges_history", (
        "CREATE TABLE IF NOT EXISTS nodes (id TEXT PRIMARY KEY, kind TEXT, label TEXT, data TEXT, source TEXT)",
        """CREATE TABLE IF NOT EXISTS edges (
          src TEXT REFERENCES nodes(id) ON DELETE CASCADE,
          relation TEXT, dst TEXT REFERENCES nodes(id) ON DELETE CASCADE,
          source TEXT, recorded_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
          effective_status TEXT NOT NULL DEFAULT 'active', PRIMARY KEY(src, relation, dst))""",
        """CREATE TABLE IF NOT EXISTS node_history (
          version_id INTEGER PRIMARY KEY, node_id TEXT NOT NULL, kind TEXT, label TEXT,
          data TEXT NOT NULL, source TEXT NOT NULL, superseded_at TEXT NOT NULL)""",
        "CREATE INDEX IF NOT EXISTS idx_nodes_kind ON nodes(kind)",
        "CREATE INDEX IF NOT EXISTS idx_edges_relation_dst ON edges(relation, dst)",
        "CREATE INDEX IF NOT EXISTS idx_edges_relation_src ON edges(relation, src)",
        "CREATE INDEX IF NOT EXISTS idx_node_history_node ON node_history(node_id)",
    )),
]


_active: ContextVar[sqlite3.Connection | None] = ContextVar("private_graph_transaction", default=None)


@contextmanager
def connection():
    """A connection to the graph; inside ``transaction()`` the transaction's own, committed once at its end."""
    owner_data.check("hồ sơ học tập (private_graph)")  # closed while an outside agent's MCP call runs
    active = _active.get()
    if active is not None:
        yield active
        return
    with open_db(DB_PATH, migrations=GRAPH_MIGRATIONS, row_factory=sqlite3.Row, foreign_keys=True) as conn:
        yield conn


@contextmanager
def transaction():
    """Every graph read and write inside goes through one connection and is committed together, or not at all
    (plan item P2: a document of facts used to open, set up and commit one connection per node and edge, and a
    failure half-way left the earlier writes behind). Nested calls join the outer transaction."""
    owner_data.check("hồ sơ học tập (private_graph)")
    if _active.get() is not None:
        yield
        return
    with open_db(DB_PATH, migrations=GRAPH_MIGRATIONS, row_factory=sqlite3.Row, foreign_keys=True) as conn:
        token = _active.set(conn)
        try:
            yield
        except BaseException:
            conn.rollback()
            raise
        finally:
            _active.reset(token)


def _in_transaction(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        with transaction():
            return function(*args, **kwargs)
    return wrapped


def node(node_id):
    node_id = canonical_node_id(node_id)
    with connection() as conn:
        row = conn.execute("SELECT * FROM nodes WHERE id=?", (node_id,)).fetchone()
    return {**dict(row), "data": json.loads(row["data"])} if row else None


def upsert(node_id, kind, label, data, source, merge=True, replace_conflicts=False, origin='chat', clear_fields=()):
    node_id = canonical_node_id(node_id)
    previous = node(node_id)
    incoming = {key: value for key, value in data.items() if value is not None and not key.startswith('__')}
    previous_data = previous['data'] if previous else {}
    for key, value in incoming.items():
        if key in previous_data and previous_data[key] is not None and not same_fact_value(key, previous_data[key], value) and merge and not replace_conflicts:
            raise FactConflict(f"{node_id}: {key} đã có giá trị khác; cần chọn giữ dữ kiện cũ hay thay thế.")
    merged = dict(previous_data) if previous and merge else {}
    for key in clear_fields:
        merged.pop(key, None)
    merged.update(incoming)
    now = datetime.now(UTC).isoformat()
    field_sources = dict(previous_data.get('__field_sources', {})) if previous and merge else {}
    for key in clear_fields:
        field_sources.pop(key, None)
    field_sources.update({key: source for key in incoming})
    merged['__field_sources'] = field_sources
    field_origins = dict(previous_data.get('__field_origins', {})) if previous and merge else {}
    for key in clear_fields:
        field_origins.pop(key, None)
    field_origins.update({key: origin for key in incoming})
    merged['__field_origins'] = field_origins
    merged['__recorded_at'] = now
    merged['__effective_status'] = 'active'
    stored_source = source if not previous or previous['source'] == source or not merge else 'mixed'
    with connection() as conn:
        if previous and (previous_data != merged or previous['label'] != label or previous['source'] != stored_source):
            conn.execute('INSERT INTO node_history (node_id, kind, label, data, source, superseded_at) VALUES (?,?,?,?,?,?)',
                         (node_id, previous['kind'], previous['label'], json.dumps(previous_data, ensure_ascii=False), previous['source'], now))
        conn.execute("INSERT INTO nodes VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET kind=excluded.kind, label=excluded.label, data=excluded.data, source=excluded.source",
                     (node_id, kind, label, json.dumps(merged, ensure_ascii=False), stored_source))


def edge(src, relation, dst, source="derived"):
    src, dst = canonical_node_id(src), canonical_node_id(dst)
    with connection() as conn:
        conn.execute("INSERT INTO edges (src, relation, dst, source) VALUES (?,?,?,?) ON CONFLICT(src, relation, dst) DO UPDATE SET source=excluded.source", (src, relation, dst, source))


FACT_FIELDS = ('title', 'credits', 'prerequisites', 'prerequisite_groups', 'equivalents', 'minimum_grade', 'grade',
               'minimum_score', 'score', 'passed')


def _normalized_fact(raw):
    fact = {key: value for key, value in dict(raw).items() if value is not None}
    fact['code'] = normalize_code(fact['code'])
    for key in ('prerequisites', 'equivalents'):
        if key in fact:
            fact[key] = [normalize_code(item) for item in fact[key]]
    if 'prerequisite_groups' in fact:
        fact['prerequisite_groups'] = [[normalize_code(item) for item in group] for group in fact['prerequisite_groups']]
    for key in ('credits', 'score', 'minimum_score'):
        if key in fact:
            fact[key] = str(Decimal(str(fact[key])))
    return fact


def prerequisite_cycle(facts):
    """The loop the new prerequisite facts would close, as "A → B → A", or None (skill_specs 7.5 E2).

    Stored edges into a course are replaced when a fact restates that course's prerequisites, as the write does."""
    requires = {}  # course -> the courses it requires
    with connection() as conn:
        for row in conn.execute("SELECT src, dst FROM edges WHERE relation='TIÊN_QUYẾT_CỦA'").fetchall():
            requires.setdefault(row['dst'].split(':', 1)[1], set()).add(row['src'].split(':', 1)[1])
        groups = {row['src']: row['dst'].split(':', 1)[1] for row in
                  conn.execute("SELECT src, dst FROM edges WHERE relation='NHÓM_TIÊN_QUYẾT_CỦA'").fetchall()}
        for row in conn.execute("SELECT src, dst FROM edges WHERE relation='LỰA_CHỌN_TRONG'").fetchall():
            if row['dst'] in groups:
                requires.setdefault(groups[row['dst']], set()).add(row['src'].split(':', 1)[1])
    for raw in facts:
        fact = _normalized_fact(raw)
        if 'prerequisites' in fact or 'prerequisite_groups' in fact:
            needed = set(fact.get('prerequisites') or []) | {code for group in fact.get('prerequisite_groups') or [] for code in group}
            requires[fact['code']] = needed

    def path(start, target, seen):
        for nxt in sorted(requires.get(start, ())):
            if nxt == target:
                return [start, nxt]
            if nxt not in seen:
                seen.add(nxt)
                rest = path(nxt, target, seen)
                if rest:
                    return [start, *rest]
        return None

    for raw in facts:
        code = normalize_code(raw['code'])
        loop = path(code, code, {code})
        if loop:
            # Printed in study order: the course taken first comes first.
            return ' → '.join(reversed(loop))
    return None


def review_facts(facts):
    """What a write of these facts would do, before the preview: new, unchanged, or replacing a stored value.

    ``changes`` lists (code, field, stored, new) for values that differ; only "chốt thay thế" writes them."""
    result = {'new': [], 'duplicates': [], 'changes': [], 'cycle': prerequisite_cycle(facts)}
    for raw in facts:
        fact = _normalized_fact(raw)
        old = node('course:' + fact['code'])
        stored = old['data'] if old and old['source'] != 'derived' else None
        if not stored:
            result['new'].append(fact['code'])
            continue
        differences = [(fact['code'], key, stored[key], fact[key]) for key in FACT_FIELDS
                       if key != 'title' and key in fact and stored.get(key) is not None
                       and not same_fact_value(key, stored[key], fact[key])]
        if 'grade' in fact and 'passed' not in fact and stored.get('passed') is not None and 'grade' not in stored \
                and stored['passed'] != (fact['grade'] != 'F'):
            differences.append((fact['code'], 'passed', stored['passed'], fact['grade'] != 'F'))
        if differences:
            result['changes'].extend(differences)
        elif all(key in ('code', 'title') or same_fact_value(key, stored.get(key), fact[key]) for key in fact):
            result['duplicates'].append(fact['code'])
        else:
            result['new'].append(fact['code'])  # adds fields the stored course did not have
    return result


@_in_transaction
def parse_and_index_document(document, *, replace_conflicts=False, origin='chat'):
    """Only typed facts confirmed by the user are passed in by the chat state machine."""
    cycle = prerequisite_cycle(document.get('facts', []))
    if cycle:
        raise RequestConflict(f'Quan hệ tiên quyết tạo thành vòng: {cycle}. Chưa ghi dữ kiện nào.')
    facts = []
    seen_facts = {}
    for raw in document.get('facts', []):
        fact = dict(raw)
        code = normalize_code(fact['code'])
        fact['code'] = code
        if fact.get('prerequisites') is not None:
            fact['prerequisites'] = [normalize_code(item) for item in fact['prerequisites']]
        if fact.get('prerequisite_groups') is not None:
            fact['prerequisite_groups'] = [[normalize_code(item) for item in group] for group in fact['prerequisite_groups']]
        if fact.get('equivalents') is not None:
            fact['equivalents'] = [normalize_code(item) for item in fact['equivalents']]
        for key in ('credits', 'score', 'minimum_score'):
            if fact.get(key) is not None:
                fact[key] = str(Decimal(str(fact[key])))
        if fact.get('minimum_grade') is not None and fact.get('minimum_score') is not None:
            raise RequestConflict(f'{code}: chỉ dùng một thang điểm tối thiểu.')
        previous_batch = seen_facts.get(code)
        if previous_batch:
            for key, value in fact.items():
                if value is not None and previous_batch.get(key) is not None and not same_fact_value(key, previous_batch[key], value):
                    raise RequestConflict(f'{code}: cùng một yêu cầu chứa hai giá trị khác nhau cho {key}.')
            previous_batch.update({key: value for key, value in fact.items() if value is not None})
            continue
        seen_facts[code] = fact
        facts.append(fact)
    semester = normalize_code(str(document['semester'])) if document.get('semester') else None
    # Check the complete batch before the first write; conflicting input cannot
    # leave a half-updated graph behind.
    for fact in facts:
        old = node('course:' + fact['code'])
        if fact.get('grade') is not None and fact.get('passed') is not None and fact['passed'] != (fact['grade'] != 'F'):
            raise RequestConflict(f"{fact['code']}: điểm và trạng thái đạt môn trong cùng yêu cầu mâu thuẫn.")
        if old and not replace_conflicts:
            old_data = old['data']
            if fact.get('passed') is not None and fact.get('grade') is None and old_data.get('grade') is not None and fact['passed'] != (old_data['grade'] != 'F'):
                raise FactConflict(f"{fact['code']}: kết quả mới mâu thuẫn với điểm đã lưu.")
            if fact.get('grade') is not None and fact.get('passed') is None and old_data.get('passed') is not None and old_data['passed'] != (fact['grade'] != 'F'):
                raise FactConflict(f"{fact['code']}: điểm mới mâu thuẫn với trạng thái đạt môn đã lưu.")
        if old and not replace_conflicts:
            if (fact.get('prerequisite_groups') is not None and old['data'].get('prerequisites') is not None) or (fact.get('prerequisites') is not None and old['data'].get('prerequisite_groups') is not None):
                raise FactConflict(f"{fact['code']}: dạng điều kiện tiên quyết đã thay đổi; cần chọn giữ hay thay thế.")
            for key, value in fact.items():
                if value is not None and old['data'].get(key) is not None and not same_fact_value(key, old['data'][key], value):
                    raise FactConflict(f"{fact['code']}: {key} đã có giá trị khác; cần chọn giữ dữ kiện cũ hay thay thế.")
        if not replace_conflicts and fact.get('credits') is not None:
            old_credits = node('credits:' + fact['code'])
            if old_credits and old_credits['data'].get('credits') is not None and not same_fact_value('credits', old_credits['data']['credits'], fact['credits']):
                raise FactConflict(f"{fact['code']}: số tín chỉ đã lưu ở nút liên quan khác dữ kiện mới.")
    if semester and not replace_conflicts:
        old = node('semester:' + semester)
        if old:
            for key in ('credit_limit', 'used_credits'):
                value = document.get(key)
                if value is not None and old['data'].get(key) is not None and not same_fact_value(key, old['data'][key], value):
                    raise FactConflict(f"Học kỳ {semester}: {key} đã có giá trị khác; cần chọn giữ dữ kiện cũ hay thay thế.")
    events = document.get('events', [])
    existing_events = schedule() if events else []
    for index, event in enumerate(events):
        if not event.get('class_code') or not event.get('semester'):
            continue
        identity = (normalize_code(event['class_code']), normalize_code(str(event['semester'])),
                    event.get('day'), event.get('start'), event.get('end'))
        for old in [*existing_events, *events[:index]]:
            if old.get('id') == event.get('id') or not old.get('class_code') or not old.get('semester'):
                continue
            old_identity = (normalize_code(old['class_code']), normalize_code(str(old['semester'])),
                            old.get('day'), old.get('start'), old.get('end'))
            if old_identity == identity:
                raise RequestConflict('Buổi học của lớp này đã có trong đồ thị; chưa ghi thêm dữ kiện nào.')
    for fact in facts:
        code = fact['code']
        clear_fields = []
        if fact.get('prerequisite_groups') is not None:
            clear_fields.append('prerequisites')
        elif fact.get('prerequisites') is not None:
            clear_fields.append('prerequisite_groups')
        old = node('course:' + code)
        if old and replace_conflicts:
            if fact.get('passed') is not None and fact.get('grade') is None and old['data'].get('grade') is not None and fact['passed'] != (old['data']['grade'] != 'F'):
                clear_fields.append('grade')
            if fact.get('grade') is not None and fact.get('passed') is None and old['data'].get('passed') is not None and old['data']['passed'] != (fact['grade'] != 'F'):
                clear_fields.append('passed')
        upsert("course:" + code, "Môn học", fact.get("title") or code, fact, "user-confirmed", replace_conflicts=replace_conflicts, origin=origin, clear_fields=clear_fields)
        upsert("code:" + code, "Mã học phần", code, {"course_code": code}, "user-confirmed", origin=origin)
        edge("course:" + code, "ĐỊNH_DANH", "code:" + code)
        if fact.get("credits") is not None:
            upsert("credits:" + code, "Số tín chỉ", str(fact["credits"]), {"credits": fact["credits"]}, "user-confirmed", replace_conflicts=replace_conflicts, origin=origin)
            edge("course:" + code, "CÓ_TÍN_CHỈ", "credits:" + code)
        if fact.get("prerequisites") is not None or fact.get('prerequisite_groups') is not None:
            with connection() as conn:
                conn.execute("DELETE FROM edges WHERE relation='TIÊN_QUYẾT_CỦA' AND dst=?", ("course:" + code,))
                # A prefix match, not LIKE: "_" in a code such as AB_1 is a LIKE wildcard (review F119).
                prefix = 'prereqgroup:' + code + ':'
                stale_groups = conn.execute("SELECT id FROM nodes WHERE substr(id, 1, ?) = ?", (len(prefix), prefix)).fetchall()
                for stale in stale_groups:
                    conn.execute('DELETE FROM edges WHERE src=? OR dst=?', (stale['id'], stale['id']))
                    conn.execute('DELETE FROM nodes WHERE id=?', (stale['id'],))
            upsert("prerequisite:" + code, "Điều kiện tiên quyết", code,
                   {"prerequisites": fact.get('prerequisites'), 'prerequisite_groups': fact.get('prerequisite_groups')},
                   "user-confirmed", merge=False, replace_conflicts=replace_conflicts, origin=origin)
        for prerequisite in fact.get("prerequisites") or []:
            if not node('course:' + prerequisite):
                upsert('course:' + prerequisite, 'Môn học', prerequisite, {'code': prerequisite}, 'derived', origin='derived')
            edge("course:" + prerequisite.upper(), "TIÊN_QUYẾT_CỦA", "course:" + code, "user-confirmed")
        for index, alternatives in enumerate(fact.get('prerequisite_groups') or []):
            group_id = f'prereqgroup:{code}:{index}'
            upsert(group_id, 'Nhóm tiên quyết HOẶC', code, {'alternatives': alternatives}, 'user-confirmed', merge=False, origin=origin)
            edge(group_id, 'NHÓM_TIÊN_QUYẾT_CỦA', 'course:' + code, 'user-confirmed')
            for prerequisite in alternatives:
                if not node('course:' + prerequisite):
                    upsert('course:' + prerequisite, 'Môn học', prerequisite, {'code': prerequisite}, 'derived', origin='derived')
                edge('course:' + prerequisite, 'LỰA_CHỌN_TRONG', group_id, 'user-confirmed')
    if semester:
        upsert("semester:" + semester, "Học kỳ", semester,
               {key: str(Decimal(str(document[key]))) if document.get(key) is not None else None for key in ('credit_limit', 'used_credits')},
               "user-confirmed", replace_conflicts=replace_conflicts, origin=origin)
    for event in document.get("events", []):
        index_event(event, "user-confirmed")


def _normalized_event(event):
    event = dict(event)
    for key in ('course_code', 'class_code', 'semester'):
        if event.get(key):
            event[key] = normalize_code(str(event[key]))
    return event


def ensure_indexable(event):
    """Raise FactConflict if ``index_event`` would refuse this event, without writing anything.

    A store that saves an event and mirrors it here checks first (plan item L3): the calendar store used to
    save the event, then fail on the graph, and report an unknown outcome for an event that was in fact saved."""
    event = _normalized_event(event)
    if event.get('class_code') and event.get('semester'):
        for old in schedule():
            if old['id'] != event['id'] and all(old.get(key) == event.get(key) for key in
                                                ('class_code', 'semester', 'day', 'start', 'end')):
                raise FactConflict('Buổi học của lớp này đã có trong đồ thị; cần kiểm tra trước khi thêm lần nữa.')
    return event


@_in_transaction
def index_event(event, source="google-confirmed"):
    event = ensure_indexable(event)
    kind = "Lịch học trên lớp" if event.get("category") == "study" else "Lịch hẹn riêng"
    if event.get("event_kind") == "deadline":
        kind = "Deadline bài tập"
    elif event.get("event_kind") == "extra_study":
        kind = "Lịch học thêm"
    node_id = "event:" + event["id"]
    with connection() as conn:
        conn.execute("DELETE FROM edges WHERE src=? OR (relation='CÓ_LỊCH' AND dst=?)", (node_id, node_id))
        if not event.get("periods"):
            conn.execute("DELETE FROM nodes WHERE id=?", ("periods:" + event["id"],))
    upsert(node_id, kind, event["title"], event, source, merge=False)
    when_id = "time:" + event["id"]
    upsert(when_id, "Thời gian Giờ/Phút", event["day"] + " " + event["start"],
           {key: event.get(key) for key in ("day", "start", "end", "recurrence", "periods")}, source, merge=False)
    edge(node_id, "DIỄN_RA_VÀO", when_id)
    if event.get("periods"):
        upsert("periods:" + event["id"], "Thời gian Thứ/Tiết", "Tiết " + event["periods"], {"day": event["day"], "periods": event["periods"]}, source, replace_conflicts=True)
        edge(node_id, "DIỄN_RA_VÀO", "periods:" + event["id"])
    upsert("reminder:" + event["id"], "Ghi chú nhắc nhở", event.get("notes") or f"Nhắc trước {event.get('reminder_minutes', 15)} phút", {"reminder_minutes": event.get("reminder_minutes", 15), "methods": event.get("reminder_methods", ["popup"])}, source, replace_conflicts=True)
    edge(node_id, "CÓ_NHẮC_HẸN", "reminder:" + event["id"])
    if event.get("room"):
        room_id = "room:" + event["room"]
        upsert(room_id, "Địa điểm Phòng/Nhà", event["room"], {}, source)
        edge(node_id, "DIỄN_RA_TẠI", room_id)
    if event.get("class_code"):
        class_id = "class:" + (event["semester"] + ":" if event.get("semester") else "") + event["class_code"]
        upsert(class_id, "Mã lớp", event["class_code"],
               {"course_code": normalize_code(event['course_code']) if event.get('course_code') else None, "semester": event.get("semester")}, source, replace_conflicts=True)
        edge(class_id, "CÓ_LỊCH", node_id)
    with connection() as conn:
        conn.execute("DELETE FROM edges WHERE relation IN ('TRÙNG_LỊCH_VỚI', 'CẢNH_BÁO_DEADLINE') AND (src=? OR dst=?)", (node_id, node_id))
    for conflict in detect_schedule_conflict([event]):
        relation = 'CẢNH_BÁO_DEADLINE' if conflict.get('severity') == 'warning' else 'TRÙNG_LỊCH_VỚI'
        edge(node_id, relation, "event:" + conflict["other_id"])


def schedule():
    with connection() as conn:
        rows = conn.execute("SELECT data FROM nodes WHERE id LIKE 'event:%'").fetchall()
    return [json.loads(row["data"]) for row in rows]


def schedule_sources():
    """Saved events with their node source (`google-confirmed`, `user-confirmed`, ...)."""
    with connection() as conn:
        rows = conn.execute("SELECT data, source FROM nodes WHERE id LIKE 'event:%'").fetchall()
    return [(json.loads(row["data"]), row["source"]) for row in rows]


def remove_google_event(remote_id):
    for event in schedule():
        if (event.get("google_id") or "sr" + event["id"].replace("-", "")) == remote_id:
            remove_event(event['id'])


def remove_event(event_id):
    with connection() as conn:
        _archive_and_remove(conn, ('event:' + event_id, 'time:' + event_id,
                                   'periods:' + event_id, 'reminder:' + event_id))


def _archive_and_remove(conn, node_ids):
    now = datetime.now(UTC).isoformat()
    for node_id in node_ids:
        row = conn.execute('SELECT * FROM nodes WHERE id=?', (node_id,)).fetchone()
        if not row:
            continue
        data = json.loads(row['data'])
        data['__effective_status'] = 'deleted'
        conn.execute('INSERT INTO node_history (node_id, kind, label, data, source, superseded_at) VALUES (?,?,?,?,?,?)',
                     (node_id, row['kind'], row['label'], json.dumps(data, ensure_ascii=False), row['source'], now))
        conn.execute('DELETE FROM edges WHERE src=? OR dst=?', (node_id, node_id))
        conn.execute('DELETE FROM nodes WHERE id=?', (node_id,))


def _check_until(event):
    """Where a draft's conflict check ends: its series' UNTIL, else a year for a series, else a week. Two weekly
    classes starting on different days (a timetable) used to reach past the one-year guard and were refused."""
    day = datetime.fromisoformat(event["day"] + "T00:00:00").replace(tzinfo=LOCAL_TZ)
    if not event.get("recurrence"):
        return day + timedelta(days=8)
    from app.core.timeutil import rrule_until
    until = rrule_until(event["recurrence"][0])
    return until + timedelta(days=1) if until else day + timedelta(days=366)


def detect_schedule_conflict(events, remote=None, unreadable=None):
    if not events:
        return []
    try:
        begin = min(datetime.fromisoformat(event["day"] + "T00:00:00").replace(tzinfo=LOCAL_TZ) for event in events)
        finish = max(_check_until(event) for event in events)
    except (KeyError, TypeError, ValueError) as exc:
        raise ScheduleDataMissing('Lịch cần kiểm tra thiếu ngày hợp lệ.') from exc
    if finish - begin > timedelta(days=367):
        raise ScheduleDataMissing('Khoảng lịch cần kiểm tra quá một năm; hãy chọn phạm vi ngắn hơn.')
    existing = schedule()
    proposed_ids = {event['id'] for event in events}
    # Keep externally-created Calendar entries in conflict checks as well.
    for item in remote or []:
        if item.get("local_id") in proposed_ids:
            continue
        start = item.get("start", {}); end = item.get("end", {})
        # An all-day entry (birthday, holiday marker) or one shown as "free" does not take up the student's time (review F017).
        if takes_no_time(item):
            continue
        start_text = start.get("dateTime") or (start.get("date", "") + "T00:00:00" + LOCAL_UTC_OFFSET)
        end_text = end.get("dateTime") or (end.get("date", "") + "T00:00:00" + LOCAL_UTC_OFFSET)
        try:
            start_dt, end_dt = datetime.fromisoformat(start_text.replace("Z", "+00:00")), datetime.fromisoformat(end_text.replace("Z", "+00:00"))
            if start_dt.utcoffset() is None or end_dt.utcoffset() is None:
                raise ScheduleDataMissing('Lịch ngoài hệ thống thiếu múi giờ.')
            existing.append({"id": item["id"], "title": item["title"], "_interval": (start_dt, end_dt)})
        except (KeyError, TypeError, ValueError) as exc:
            raise ScheduleDataMissing('Lịch ngoài hệ thống thiếu ngày hoặc giờ hợp lệ.') from exc
    conflicts = []
    # A broken saved event is skipped and named; a broken proposed event still stops the check.
    intervals = {id(item): [item['_interval']] if '_interval' in item else readable_occurrences(item, begin, finish, unreadable)
                 for item in existing}
    intervals.update({id(item): occurrences(item, begin, finish) for item in events})
    for index, event in enumerate(events):
        own = intervals[id(event)]
        for other in [*existing, *events[:index]]:
            if other["id"] in {event["id"], "sr" + event["id"].replace("-", "")}:
                continue
            if event.get('semester') and other.get('semester') and normalize_code(str(event['semester'])) != normalize_code(str(other['semester'])):
                continue
            other_times = intervals[id(other)]
            deadline_pair = event.get('event_kind') == 'deadline' or other.get('event_kind') == 'deadline'
            found = next(((left, right, other_start, other_end) for left, right in own for other_start, other_end in other_times
                          if (left == other_start if deadline_pair else left < other_end and other_start < right)), None)
            if found:
                left, right, _, other_end = found
                proposed_start = other_end.astimezone(LOCAL_TZ)
                blocked = []
                for candidate in [*existing, *events]:
                    if candidate["id"] == event["id"]:
                        continue
                    if event.get('semester') and candidate.get('semester') and normalize_code(str(event['semester'])) != normalize_code(str(candidate['semester'])):
                        continue
                    blocked.extend(intervals[id(candidate)])
                duration = right - left
                for busy_start, busy_end in sorted(blocked):
                    if proposed_start + duration > busy_start and proposed_start < busy_end:
                        proposed_start = busy_end.astimezone(LOCAL_TZ)
                proposed_end = proposed_start + duration
                suggestion = f"có thể dời đến {proposed_start:%Y-%m-%d %H:%M}–{proposed_end:%H:%M}" if proposed_end < finish else "cần chọn khoảng ngày khác để tìm giờ trống"
                conflicts.append({"event_id": event["id"], "other_id": other["id"], "event": event["title"], "other": other["title"], "start": str(left), "end": str(right), "suggestion": suggestion,
                                  'severity': 'warning' if deadline_pair else 'conflict'})
    return conflicts


def check_schedule_conflicts(events, remote=None):
    unreadable = []
    try:
        conflicts = detect_schedule_conflict(events, remote, unreadable)
    except ScheduleDataMissing as exc:
        return {'status': 'insufficient_data', 'missing': [str(exc)], 'conflicts': [], 'warnings': [], 'unreadable': []}
    blocking = [item for item in conflicts if item['severity'] == 'conflict']
    warnings = [item for item in conflicts if item['severity'] == 'warning']
    return {'status': 'conflict' if blocking else 'clear', 'missing': [], 'conflicts': blocking, 'warnings': warnings,
            'unreadable': sorted(set(unreadable))}
