"""Pure todo-list logic: a state is {"next_id": int, "todos": [{"id": str, "text": str, "done": bool}]}."""

FILTERS = {'all': lambda t: True, 'active': lambda t: not t['done'], 'done': lambda t: t['done']}


def empty():
    return {'next_id': 1, 'todos': []}


def add(state, text):
    text = (text or '').strip()
    if not text:
        return state
    todo = {'id': str(state['next_id']), 'text': text, 'done': False}
    return {'next_id': state['next_id'] + 1, 'todos': state['todos'] + [todo]}


def find(state, tid):
    return next((t for t in state['todos'] if t['id'] == tid), None)


def _update(state, tid, fn):
    return dict(state, todos=[fn(t) if t['id'] == tid else t for t in state['todos']])


def toggle(state, tid):
    return _update(state, tid, lambda t: dict(t, done=not t['done']))


def delete(state, tid):
    return dict(state, todos=[t for t in state['todos'] if t['id'] != tid])


def edit(state, tid, text):
    text = (text or '').strip()
    return _update(state, tid, lambda t: dict(t, text=text)) if text else state


def normalize_filter(f):
    return f if f in FILTERS else 'all'


def visible(state, f):
    return [t for t in state['todos'] if FILTERS[normalize_filter(f)](t)]


def items_left(state):
    n = sum(not t['done'] for t in state['todos'])
    return f"{n} item left" if n == 1 else f"{n} items left"
