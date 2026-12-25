"""Prerequisites, grades and the credit limit of a registration, checked against the private graph's facts.

``academic_check`` reads the graph through private_graph.connection(), so a test that points private_graph.DB_PATH
elsewhere moves this check with it; ``check`` is the same check on facts already read, or sent by a caller
(``given_records``).
"""
import json
from decimal import Decimal

from app.core.codes import normalize_code
from mcp_servers.services.study_profile.private_graph import connection

# HUST letter grades, lowest first; the + steps exist (review F110), so 'B+' is between B and A.
GRADE_RANKS = {grade: rank for rank, grade in enumerate(('F', 'D', 'D+', 'C', 'C+', 'B', 'B+', 'A', 'A+'))}


def academic_check(registrations, semester):
    """``check`` on the facts saved in the study profile."""
    with connection() as conn:
        rows = conn.execute("SELECT id, data, source FROM nodes WHERE kind IN ('Môn học', 'Mã lớp', 'Học kỳ', 'Đăng ký học phần') LIMIT 10001").fetchall()
    if len(rows) > 10000:
        return {'status': 'insufficient_data', 'certainty': 'unknown', 'missing': ['đồ thị quá lớn để kiểm tra tự động'],
                'failures': [], 'selected_credits': 0, 'evidence_sources': []}
    return check(registrations, semester,
                 {row['id']: {'data': json.loads(row['data']), 'source': row['source']} for row in rows})


GIVEN = 'caller'  # source of the facts an agent outside the app sent with its call


def given_records(courses, semester=None, used_credits=None, credit_limit=None):
    """``check``'s records from the facts a caller sent: courses (code, credits, grade, score, passed, equivalents,
    prerequisites, prerequisite_groups, minimum_grade, minimum_score) and the semester's credits. ValueError for a code
    that is not one."""
    records = {}
    for course in courses:
        data = {key: value for key, value in course.items() if key != 'code' and value is not None}
        for key in ('equivalents', 'prerequisites'):
            if key in data:
                data[key] = [normalize_code(code) for code in data[key]]
        if 'prerequisite_groups' in data:
            data['prerequisite_groups'] = [[normalize_code(code) for code in group] for group in data['prerequisite_groups']]
        records['course:' + normalize_code(course['code'])] = {'data': data, 'source': GIVEN}
    if semester:
        term = {'used_credits': used_credits, 'credit_limit': credit_limit}
        records['semester:' + normalize_code(semester)] = {
            'data': {key: value for key, value in term.items() if value is not None}, 'source': GIVEN}
    return records


def check(registrations, semester, records):
    """The registration against ``records`` ({node id: {data, source}}); nothing is read here.

    ``credit_limit_exceeded`` is set apart from the other failures: registration refuses that draft, while a
    missing prerequisite stays advice the student may overrule (skill_specs 7.2 A4)."""
    missing, failures, selected = [], [], Decimal(0)
    over_limit = False
    no_credits = []  # courses of the registration without a saved credit count: the limit sum leaves them out
    semester = normalize_code(str(semester)) if semester else None
    sources = set()
    equivalents = {}
    for node_id, record in records.items():
        if not node_id.startswith('course:'):
            continue
        code = node_id.split(':', 1)[1]
        for other in record['data'].get('equivalents') or []:
            other = normalize_code(other)
            equivalents.setdefault(code, set()).add(other)
            equivalents.setdefault(other, set()).add(code)

    def equivalent_codes(code):
        found, queue = set(), [code]
        while queue and len(found) <= 10000:
            current = queue.pop()
            if current not in found:
                found.add(current)
                queue.extend(equivalents.get(current, set()) - found)
        return found

    def course_result(code, minimum_grade=None, minimum_score=None):
        record = records.get('course:' + code)
        if not record:
            return None
        data = record['data']
        sources.add(data.get('__field_sources', {}).get('passed', record['source']))
        if data.get('passed') is not None and str(data.get('grade') or '').strip().upper() in GRADE_RANKS and data['passed'] != (data['grade'] != 'F'):
            return None
        if data.get('passed') is not None:
            if data['passed'] is False:
                return False
            if minimum_grade is None and minimum_score is None:
                return True
        if minimum_score is not None:
            score = data.get('score')
            if score is None:
                return None
            sources.add(data.get('__field_sources', {}).get('score', record['source']))
            return Decimal(str(score)) >= Decimal(str(minimum_score))
        grade = data.get('grade')
        if grade is None:
            return True if data.get('passed') is True and minimum_grade is None else None
        sources.add(data.get('__field_sources', {}).get('grade', record['source']))
        grade = str(grade).strip().upper()
        ranks = GRADE_RANKS
        if grade not in ranks:
            return None
        if minimum_grade is None:
            return grade != 'F'
        required = str(minimum_grade).strip().upper()
        return ranks[grade] >= ranks[required] if required in ranks else None

    seen = set()
    for item in registrations:
        code = item.get("course_code")
        if not code and item.get("class_code"):
            try:
                class_code = normalize_code(item['class_code'])
                mapped = records.get('class:' + semester + ':' + class_code) if semester else None
                code = mapped['data'].get('course_code') if mapped else None
            except ValueError:
                code = None
        if not code:
            missing.append(f"học phần tương ứng lớp {item.get('class_code', '?')} để kiểm tra tiên quyết")
            continue
        try:
            code = normalize_code(code)
        except ValueError:
            missing.append('mã học phần hợp lệ để kiểm tra điều kiện')
            continue
        if code in seen:
            continue
        seen.add(code)
        course = records.get('course:' + code)
        data = course['data'] if course else {}
        if data.get("credits") is None:
            missing.append(f"số tín chỉ của {code}")
            no_credits.append(code)
        else:
            sources.add(data.get('__field_sources', {}).get('credits', course['source']))
            enrolled = records.get('enrollment:' + str(semester) + ':' + code)
            if not enrolled:
                selected += Decimal(str(data['credits']))
        groups = data.get('prerequisite_groups')
        if groups is None and data.get('prerequisites') is not None:
            groups = [[code] for code in data['prerequisites']]
        if groups is None:
            missing.append(f"điều kiện tiên quyết của {code} (ghi rõ nếu không có)")
        else:
            sources.add(data.get('__field_sources', {}).get('prerequisite_groups', data.get('__field_sources', {}).get('prerequisites', course['source'])))
            if data.get('minimum_grade') is not None:
                sources.add(data.get('__field_sources', {}).get('minimum_grade', course['source']))
            if data.get('minimum_score') is not None:
                sources.add(data.get('__field_sources', {}).get('minimum_score', course['source']))
        for group in groups or []:
            alternatives = []
            for prerequisite in group:
                prerequisite = normalize_code(prerequisite)
                alternatives.extend(equivalent_codes(prerequisite))
            outcomes = [course_result(candidate, data.get('minimum_grade'), data.get('minimum_score')) for candidate in set(alternatives)]
            if any(outcome is True for outcome in outcomes):
                continue
            if any(outcome is None for outcome in outcomes):
                missing.append(f"kết quả đã đạt/chưa đạt của {' hoặc '.join(group)}")
            else:
                failures.append(f"{code}: chưa đạt tiên quyết {' hoặc '.join(group)}")
    term = records.get('semester:' + semester) if semester else None
    data = term['data'] if term else {}
    if semester and data.get('used_credits') is None:
        missing.append(f'tín chỉ đã dùng của học kỳ {semester}')
    if semester and data.get('credit_limit') is None:
        missing.append(f'giới hạn tín chỉ của học kỳ {semester}')
    if data.get("used_credits") is not None and data.get("credit_limit") is not None:
        sources.update({data.get('__field_sources', {}).get(key, term['source']) for key in ('used_credits', 'credit_limit')})
        if Decimal(str(data['used_credits'])) + selected > Decimal(str(data['credit_limit'])):
            over_limit = True
            failures.append(f"Tổng tín chỉ {data['used_credits']} + {selected} vượt giới hạn {data['credit_limit']} trong dữ liệu đã cung cấp")
    status = 'not_met' if failures else 'insufficient_data' if missing else 'met'
    limit_note = None
    if not over_limit:
        # A limit the student saved and that could not be checked (or only in part) is said, never shown as checked.
        if not semester:
            if any(key.startswith('semester:') and record['data'].get('credit_limit') is not None for key, record in records.items()):
                limit_note = 'chưa biết học kỳ nên chưa kiểm tra được giới hạn tín chỉ đã lưu trong hồ sơ'
        elif data.get('credit_limit') is not None:
            if data.get('used_credits') is None:
                limit_note = (f'chưa kiểm tra được giới hạn tín chỉ học kỳ {semester} vì hồ sơ chưa có số tín chỉ đã dùng '
                              'của học kỳ này')
            elif no_credits:
                limit_note = (f'giới hạn tín chỉ học kỳ {semester} mới tính trên các học phần đã có số tín chỉ; '
                              f'hồ sơ chưa có số tín chỉ của {", ".join(no_credits)} nên tổng có thể vượt giới hạn')
    if limit_note and all(record['source'] == GIVEN for record in records.values()):
        limit_note = limit_note.replace('hồ sơ', 'dữ liệu gửi kèm')
    certainty = 'caller-declared' if sources and sources <= {GIVEN} else 'school-confirmed' if sources and sources <= {'portal-confirmed'} else 'user-declared' if sources and sources <= {'user-confirmed'} else 'mixed-or-unknown'
    return {"status": status, "certainty": certainty, "evidence_sources": sorted(sources),
            "missing": sorted(set(missing)), "failures": failures, "credit_limit_exceeded": over_limit,
            "credit_limit_note": limit_note,
            "selected_credits": int(selected) if selected == selected.to_integral_value() else float(selected)}
