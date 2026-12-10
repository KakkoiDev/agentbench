"""Hidden tests for 01-todo. See spec.md for the contract."""
import re
from html.parser import HTMLParser
from urllib.parse import quote

from ladder_test import *


class _StartTags(HTMLParser):
    def __init__(self, tid):
        super().__init__()
        self.tid, self.found = tid, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get('data-testid') == self.tid:
            self.found.append(a)


def tag_attrs(html, tid):
    """The attributes of every element with data-testid=tid (start tags only: robust to void elements inside it)."""
    p = _StartTags(tid)
    p.feed(html)
    return p.found


def items(c, query=''):
    """The listed todos: [{id, done, text}] in page order."""
    r = c.get('/' + query)
    assert r.status == 200, f'GET /{query} answered {r.status}'
    rows, texts = tag_attrs(r.text, 'todo-item'), r.testids('todo-text')
    assert len(rows) == len(texts), f'{len(rows)} todo-item elements but {len(texts)} todo-text elements'
    return [dict(id=row.get('data-id'), done=row.get('data-done'), text=t['text']) for row, t in zip(rows, texts)]


def texts(c, query=''):
    return [t['text'] for t in items(c, query)]


def add(c, text):
    r = c.post('/todos', {'text': text})
    assert r.status < 400, f'POST /todos answered {r.status}'


def by_text(c, text):
    found = [t for t in items(c) if t['text'] == text]
    assert len(found) == 1, f'expected one todo {text!r}, found {len(found)}: {texts(c)}'
    return found[0]


def act(c, tid, action, **form):
    return c.post(f'/todos/{quote(tid, safe="")}/{action}', form or {})


def left(c, query=''):
    found = c.get('/' + query).testids('items-left')
    assert len(found) == 1, f'expected one items-left element, found {len(found)}'
    return found[0]['text']


def restart(app):
    """App.restart(), closing the old log first (an unclosed log prints a ResourceWarning into the -v output)."""
    app.log.close()
    app.restart()


def tid(page, name):
    return page.locator(f'[data-testid="{name}"]')


def item_locator(page, text):
    return tid(page, 'todo-item').filter(has=page.locator('[data-testid="todo-text"]', has_text=re.compile(f'^\\s*{re.escape(text)}\\s*$')))


class M1AddAndList(AppTest):
    def test_m1_add_and_list_in_order(self):
        c = self.client()
        add(c, 'Buy milk')
        add(c, 'Walk the dog')
        got = items(c)
        self.assertEqual([t['text'] for t in got][-2:], ['Buy milk', 'Walk the dog'])
        self.assertEqual([t['done'] for t in got][-2:], ['false', 'false'])
        ids = [t['id'] for t in got]
        self.assertTrue(all(ids), f'every todo-item needs a data-id: {ids}')
        self.assertEqual(len(set(ids)), len(ids), f'ids must be unique: {ids}')

    def test_m1_text_is_trimmed(self):
        c = self.client()
        add(c, '  \t Call mom \t  ')
        self.assertEqual(texts(c)[-1], 'Call mom')
        # whitespace collapses in the text, so look for the untrimmed text anywhere in the page (an input's value, ...)
        self.assertNotIn('\t Call mom \t', c.get('/').text, 'the text must be stored trimmed')

    def test_m1_empty_input_adds_nothing(self):
        c = self.client()
        add(c, 'Something real')
        before = texts(c)
        add(c, '')
        add(c, '    ')
        add(c, ' \t ')
        self.assertEqual(texts(c), before)

    def test_m1_text_shown_as_plain_text(self):
        c = self.client()
        add(c, '<b>bold</b> & co')
        self.assertIn('<b>bold</b> & co', texts(c))

    def test_m1_ui_add_with_the_form(self):
        from playwright.sync_api import expect
        with browser() as b:
            page = b.new_page()
            page.goto(self.app.url + '/')
            tid(page, 'new-todo-input').fill('Read a book')
            tid(page, 'add-button').click()
            expect(item_locator(page, 'Read a book')).to_have_count(1)
            expect(tid(page, 'new-todo-input')).to_have_value('')
            tid(page, 'new-todo-input').fill('Water the plants')
            tid(page, 'new-todo-input').press('Enter')
            expect(item_locator(page, 'Water the plants')).to_have_count(1)
            expect(item_locator(page, 'Read a book')).to_have_count(1)


class M2DoneAndDelete(AppTest):
    def test_m2_toggle_done_and_back(self):
        c = self.client()
        add(c, 'Pay rent')
        t = by_text(c, 'Pay rent')
        self.assertEqual(t['done'], 'false')
        self.assertLess(act(c, t['id'], 'toggle').status, 400)
        self.assertEqual(by_text(c, 'Pay rent')['done'], 'true')
        self.assertLess(act(c, t['id'], 'toggle').status, 400)
        self.assertEqual(by_text(c, 'Pay rent')['done'], 'false')

    def test_m2_toggle_only_that_todo(self):
        c = self.client()
        add(c, 'First thing')
        add(c, 'Second thing')
        act(c, by_text(c, 'Second thing')['id'], 'toggle')
        self.assertEqual(by_text(c, 'First thing')['done'], 'false')
        self.assertEqual(by_text(c, 'Second thing')['done'], 'true')

    def test_m2_delete(self):
        c = self.client()
        add(c, 'Keep me')
        add(c, 'Delete me')
        keep = by_text(c, 'Keep me')
        self.assertLess(act(c, by_text(c, 'Delete me')['id'], 'delete').status, 400)
        self.assertNotIn('Delete me', texts(c))
        self.assertEqual(by_text(c, 'Keep me'), keep)

    def test_m2_unknown_id_is_404(self):
        c = self.client()
        add(c, 'Untouched')
        before = items(c)
        self.assertEqual(act(c, 'no-such-todo', 'toggle').status, 404)
        self.assertEqual(act(c, 'no-such-todo', 'delete').status, 404)
        self.assertEqual(items(c), before)

    def test_m2_ui_toggle_and_delete(self):
        from playwright.sync_api import expect
        c = self.client()
        add(c, 'Click me done')
        with browser() as b:
            page = b.new_page()
            page.goto(self.app.url + '/')
            row = item_locator(page, 'Click me done')
            expect(row).to_have_attribute('data-done', 'false')
            row.locator('[data-testid="toggle-button"]').click()
            expect(item_locator(page, 'Click me done')).to_have_attribute('data-done', 'true')
            item_locator(page, 'Click me done').locator('[data-testid="toggle-button"]').click()
            expect(item_locator(page, 'Click me done')).to_have_attribute('data-done', 'false')
            item_locator(page, 'Click me done').locator('[data-testid="delete-button"]').click()
            expect(item_locator(page, 'Click me done')).to_have_count(0)
        self.assertNotIn('Click me done', texts(c))


class M3Counter(AppTest):
    def test_m3_items_left_counter(self):
        c = self.client()
        self.assertEqual(left(c), '0 items left')
        add(c, 'One')
        self.assertEqual(left(c), '1 item left')
        add(c, 'Two')
        add(c, 'Three')
        self.assertEqual(left(c), '3 items left')
        act(c, by_text(c, 'Two')['id'], 'toggle')
        self.assertEqual(left(c), '2 items left')
        act(c, by_text(c, 'Three')['id'], 'toggle')
        self.assertEqual(left(c), '1 item left')
        act(c, by_text(c, 'One')['id'], 'toggle')
        self.assertEqual(left(c), '0 items left')
        act(c, by_text(c, 'One')['id'], 'toggle')
        act(c, by_text(c, 'Two')['id'], 'delete')
        self.assertEqual(left(c), '1 item left')
        act(c, by_text(c, 'One')['id'], 'delete')
        self.assertEqual(left(c), '0 items left')


class M3Filters(AppTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        c = Client(cls.app.url)
        for t in ('Apples', 'Bread', 'Cheese', 'Dates'):
            add(c, t)
        for t in ('Bread', 'Dates'):
            act(c, by_text(c, t)['id'], 'toggle')

    def test_m3_filters_list_the_right_todos(self):
        c = self.client()
        self.assertEqual(texts(c, '?filter=active'), ['Apples', 'Cheese'])
        self.assertEqual(texts(c, '?filter=done'), ['Bread', 'Dates'])
        self.assertEqual(texts(c, '?filter=all'), ['Apples', 'Bread', 'Cheese', 'Dates'])
        self.assertEqual(texts(c), ['Apples', 'Bread', 'Cheese', 'Dates'])
        self.assertEqual(texts(c, '?filter=whatever'), ['Apples', 'Bread', 'Cheese', 'Dates'])

    def test_m3_counter_ignores_the_filter(self):
        c = self.client()
        for q in ('', '?filter=all', '?filter=active', '?filter=done'):
            self.assertEqual(left(c, q), '2 items left', q)

    def test_m3_filter_links(self):
        r = self.client().get('/')
        for f in ('all', 'active', 'done'):
            found = tag_attrs(r.text, f'filter-{f}')
            self.assertEqual(len(found), 1, f'filter-{f}')
            self.assertEqual(found[0].get('href'), f'/?filter={f}')

    def test_m3_ui_filters(self):
        from playwright.sync_api import expect
        with browser() as b:
            page = b.new_page()
            page.goto(self.app.url + '/')
            listed = tid(page, 'todo-text')
            tid(page, 'filter-active').click()
            expect(listed).to_have_text(['Apples', 'Cheese'])
            tid(page, 'filter-done').click()
            expect(listed).to_have_text(['Bread', 'Dates'])
            expect(tid(page, 'items-left')).to_have_text('2 items left')
            tid(page, 'filter-all').click()
            expect(listed).to_have_text(['Apples', 'Bread', 'Cheese', 'Dates'])


class M4RestartAndEdit(AppTest):
    def test_m4_state_survives_restart(self):
        c = self.client()
        for t in ('Alpha', 'Beta', 'Gamma', 'Delta'):
            add(c, t)
        act(c, by_text(c, 'Beta')['id'], 'toggle')
        act(c, by_text(c, 'Gamma')['id'], 'delete')
        before, before_left = items(c), left(c)
        self.assertEqual(by_text(c, 'Beta')['done'], 'true')
        restart(self.app)
        c = self.client()
        self.assertEqual(items(c), before)
        self.assertEqual(left(c), before_left)
        add(c, 'Epsilon')
        after = items(c)
        self.assertEqual([t['text'] for t in after][-1], 'Epsilon')
        ids = [t['id'] for t in after]
        self.assertEqual(len(set(ids)), len(ids), f'a new todo after a restart got an id already in use: {ids}')

    def test_m4_edit_text(self):
        c = self.client()
        add(c, 'Old text')
        add(c, 'Neighbour')
        t = by_text(c, 'Old text')
        act(c, t['id'], 'toggle')
        order = [x['id'] for x in items(c)]
        self.assertLess(act(c, t['id'], 'edit', text='  New text  ').status, 400)
        self.assertNotIn('Old text', texts(c))
        self.assertEqual(by_text(c, 'New text'), dict(t, text='New text', done='true'))
        self.assertEqual([x['id'] for x in items(c)], order)
        r = c.get('/')
        values = [e['attrs'].get('value') for e in r.testids('edit-input')]
        self.assertIn('New text', values, 'the edit-input of an edited todo holds its new, trimmed text')

    def test_m4_edit_to_empty_changes_nothing(self):
        c = self.client()
        add(c, 'Stays the same')
        t = by_text(c, 'Stays the same')
        act(c, t['id'], 'edit', text='   ')
        self.assertEqual(by_text(c, 'Stays the same'), t)
        self.assertEqual(act(c, 'no-such-todo', 'edit', text='x').status, 404)

    def test_m4_edit_survives_restart(self):
        c = self.client()
        add(c, 'Draft title')
        t = by_text(c, 'Draft title')
        act(c, t['id'], 'edit', text='Final title')
        restart(self.app)
        self.assertEqual(by_text(self.client(), 'Final title')['id'], t['id'])

    def test_m4_ui_edit(self):
        from playwright.sync_api import expect
        c = self.client()
        add(c, 'Typo tset')
        with browser() as b:
            page = b.new_page()
            page.goto(self.app.url + '/')
            row = item_locator(page, 'Typo tset')
            row.locator('[data-testid="edit-input"]').fill('Typo test')
            row.locator('[data-testid="save-button"]').click()
            expect(item_locator(page, 'Typo test')).to_have_count(1)
            expect(item_locator(page, 'Typo tset')).to_have_count(0)
        self.assertIn('Typo test', texts(c))
