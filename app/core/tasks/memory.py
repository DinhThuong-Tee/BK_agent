"""Bounded task snapshots. Store facts and pending work, never credentials."""
from copy import deepcopy


def task_label(task):
    intent = task.get('intent', {})
    names = [event.get('title') for event in intent.get('events', []) if event.get('title')]
    names += [item.get('course_code') or item.get('class_code') for item in intent.get('registrations', [])]
    return ', '.join(filter(None, names))[:180] or intent.get('query') or intent.get('action', 'Công việc')


def archive_pending(state):
    task = state.get('pending')
    if not task or task.get('saved'):
        return
    archived = [item for item in state.get('task_archive', []) if item.get('id') != task['id']]
    archived.append(deepcopy(task))
    state['task_archive'] = archived[-10:]


def context(state):
    tasks = ([state['pending']] if state.get('pending') else []) + list(reversed(state.get('task_archive', [])))
    items = []
    for item in tasks[:11]:
        active = bool(state.get('pending') and item['id'] == state['pending']['id'])
        items.append({'id': item['id'], 'label': task_label(item), 'action': item.get('intent', {}).get('action'),
                      'active': active, 'status': status(item, active), 'expires_at': item.get('expires_at')})
    return items


def status(task, active):
    """Words for the held-work list (skill_specs 7.6 tasks_list)."""
    if not active:
        return 'tạm giữ'
    if task.get('confirmed'):
        return 'đang thực hiện'
    return 'chờ bạn chốt' if task.get('awaiting_confirmation') else 'đang chờ bổ sung thông tin'


def switch(state, task_id):
    current = state.get('pending')
    if current and current['id'] == task_id:
        # "Quay lại việc đăng ký lớp" while that work is the open one: show it again; consent is asked again.
        current['confirmed'] = False
        return task_label(current)
    target = next((item for item in state.get('task_archive', []) if item['id'] == task_id), None)
    if not target:
        return None
    target = deepcopy(target)
    archive_pending(state)
    state['task_archive'] = [item for item in state.get('task_archive', []) if item['id'] != task_id]
    # Previous consent never silently authorizes a restored task's external writes.
    target['confirmed'] = False
    for key in ('awaiting_confirmation', 'expires_at', 'confirmed_at', 'portal_phase', 'portal_codes'):
        target.pop(key, None)  # a portal step half-done before the switch is started over after a new 'chốt'
    state['pending'] = target
    return task_label(target)
