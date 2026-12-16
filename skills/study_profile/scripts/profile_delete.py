"""Deleting academic facts from the study profile: what a delete would remove (``deletion_targets``), one course's
facts (``remove_course``) and one semester's class with its own timetable events (``remove_class``).

There is no approval step yet, so no app code calls these (tests/study_profile/test_profile_delete_gate.py). The store
is ``private_graph``, read as ``private_graph.<name>`` so a test that moves ``DB_PATH`` moves these too.
"""
from app.core.codes import normalize_code
from mcp_servers.services.study_profile import private_graph


def deletion_targets(kind, code, semester=None):
    """Return the exact nodes a confirmed academic delete would remove."""
    code = normalize_code(code)
    with private_graph.connection() as conn:
        if kind == 'course':
            prefix = 'prereqgroup:' + code + ':'  # a prefix match, not LIKE: "_" is a LIKE wildcard (review F119)
            rows = conn.execute("SELECT id FROM nodes WHERE id IN (?,?,?,?) OR substr(id, 1, ?) = ?",
                                ('course:' + code, 'code:' + code, 'credits:' + code,
                                 'prerequisite:' + code, len(prefix), prefix)).fetchall()
            return sorted(row['id'] for row in rows)
        if kind == 'class' and semester:
            class_id = 'class:' + normalize_code(str(semester)) + ':' + code
            rows = conn.execute("SELECT dst FROM edges WHERE src=? AND relation='CÓ_LỊCH'", (class_id,)).fetchall()
            ids = [class_id]
            for row in rows:
                event_id = row['dst'].split(':', 1)[1]
                ids.extend(prefix + ':' + event_id for prefix in ('event', 'time', 'periods', 'reminder'))
            return sorted(node_id for node_id in ids if conn.execute('SELECT 1 FROM nodes WHERE id=?', (node_id,)).fetchone())
    raise ValueError('Cần xác định loại dữ kiện và học kỳ của lớp để xóa.')


def remove_course(code, *, confirm_multiple=False, expected_ids=None):
    """Remove only academic facts for one course; retain independent class events."""
    code = normalize_code(code)
    with private_graph.connection() as conn:
        prefix = 'prereqgroup:' + code + ':'  # a prefix match, not LIKE: "_" is a LIKE wildcard (review F119)
        rows = conn.execute("SELECT id FROM nodes WHERE id IN (?,?,?,?) OR substr(id, 1, ?) = ?",
                            ('course:' + code, 'code:' + code, 'credits:' + code,
                             'prerequisite:' + code, len(prefix), prefix)).fetchall()
        ids = [row['id'] for row in rows]
        if expected_ids is not None and sorted(ids) != sorted(expected_ids):
            raise private_graph.FactConflict('Dữ kiện môn đã thay đổi sau bản xem trước; cần xem lại trước khi xóa.')
        if len(ids) > 1 and not confirm_multiple:
            raise private_graph.FactConflict(f'{code} có {len(ids)} nút liên quan; cần xác nhận xóa toàn bộ dữ kiện học phần này.')
        private_graph._archive_and_remove(conn, ids)
    return len(ids)


def remove_class(class_code, semester, *, confirm_multiple=False, expected_ids=None):
    """Remove one semester's class and its own timetable events, preserving rooms."""
    class_id = 'class:' + normalize_code(str(semester)) + ':' + normalize_code(class_code)
    with private_graph.connection() as conn:
        event_ids = [row['dst'].split(':', 1)[1] for row in conn.execute(
            "SELECT dst FROM edges WHERE src=? AND relation='CÓ_LỊCH'", (class_id,))]
        ids = [class_id]
        for event_id in event_ids:
            ids.append('event:' + event_id)
            ids.extend(prefix + ':' + event_id for prefix in ('time', 'periods', 'reminder'))
        existing = [node_id for node_id in ids if conn.execute('SELECT 1 FROM nodes WHERE id=?', (node_id,)).fetchone()]
        if expected_ids is not None and sorted(existing) != sorted(expected_ids):
            raise private_graph.FactConflict('Dữ kiện lớp đã thay đổi sau bản xem trước; cần xem lại trước khi xóa.')
        if len(existing) > 1 and not confirm_multiple:
            raise private_graph.FactConflict(f'{class_id} có {len(existing)} nút liên quan; cần xác nhận xóa lịch lớp trong học kỳ này.')
        private_graph._archive_and_remove(conn, existing)
    return len(existing)
