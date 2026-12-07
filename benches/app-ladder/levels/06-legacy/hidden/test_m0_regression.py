"""m0: the change requests did not break the project: existing features still work, the project's own test suite
passes and grew (new tests in the project's style), and the project's practices hold (no dependencies, no second
framework, routes in src/routes.js). The checks of existing behaviour only count on a changed project."""
import json
import re

from ladder_test import *
from shelfwise import *


class M0Regression(AppTest):
    ENV = {'LIBRARY_TODAY': '2026-03-20'}

    def test_m0_existing_features_still_work(self):
        require_changed(self)
        c = self.client()
        r = c.get('/')
        self.assertEqual(r.status, 200)
        self.assertTrue(r.testids('stat-books'), 'the home page lost its numbers')

        r = c.post('/books', {'title': '', 'author': 'Nobody'})
        self.assertEqual((r.status, error_message(r)), (400, 'Title is required.'))
        book = add_book(c, 'Dune', 'Frank Herbert', isbn='978-0-441-17271-9', year='1965')
        other = add_book(c, 'Emma', 'Jane Austen')
        r = c.get(f'/books/{book}')
        self.assertEqual((one(r, 'book-title'), one(r, 'book-status')), ('Dune', 'Available'))
        rows = c.get('/books').testids('book-row')
        self.assertEqual({x['attrs'].get('data-book-id') for x in rows}, {str(book), str(other)})

        rosa = add_member(c, 'Rosa Diaz', 'rosa@example.org')
        r = c.post('/members', {'name': 'R. Diaz', 'email': 'ROSA@example.org'})
        self.assertEqual((r.status, error_message(r)), (409, 'A member with this email already exists.'))

        r = lend(c, book, rosa, '2026-03-01')
        self.assertEqual(r.status, 200, error_message(r))
        self.assertEqual(one(c.get(f'/books/{book}'), 'book-status'), 'On loan to Rosa Diaz, due 2026-03-15')
        r = lend(c, book, rosa, '2026-03-02')
        self.assertEqual((r.status, error_message(r)), (409, 'This book is already on loan.'))
        self.assertIn(str(loan_id(c, rosa, book)), {x['attrs'].get('data-loan-id') for x in c.get('/loans').testids('loan-row')})

        # renewing: once, 14 days from the due date
        lend(c, other, rosa, '2026-03-15')
        lid = loan_id(c, rosa, other)
        self.assertEqual(c.post(f'/loans/{lid}/renew').status, 200)
        due = [x['text'] for x in c.get(f'/members/{rosa}').testids('loan-due')]
        self.assertTrue(any(d.startswith('2026-04-12') for d in due), due)
        r = c.post(f'/loans/{lid}/renew')
        self.assertEqual((r.status, error_message(r)), (409, 'This loan was already renewed.'))

        # a very late return: the $10.00 cap, then paying
        r = give_back(c, loan_id(c, rosa, book), '2026-04-30')
        self.assertEqual(r.status, 200, error_message(r))
        page = c.get(f'/members/{rosa}')
        self.assertEqual(one(page, 'member-fines'), '$10.00')
        self.assertEqual(cents(page.testids('past-loan-row')[0]['text']), 1000)
        self.assertEqual(c.post(f'/members/{rosa}/pay').status, 200)
        self.assertEqual(one(c.get(f'/members/{rosa}'), 'member-fines'), '$0.00')

        self.assertEqual(c.get('/books/9999').status, 404)
        self.assertEqual(c.get('/static/style.css').status, 200)
        self.assertEqual(c.get('/loans/overdue').status, 200)

    def test_m0_project_suite_passes_and_grew(self):
        s = project_suite()
        self.assertTrue(s['tests'] > 0 and s['failed'] == 0 and s['code'] == 0,
                        f"the project's own suite (node --test) does not pass: {s['failed']} of {s['tests']} failed\n{s['output'][-2500:]}")
        self.assertGreater(s['passed'], BASELINE_TESTS,
                           f"the project's suite passes {s['passed']} tests; it started with {BASELINE_TESTS}: the changes came without tests")

    def test_m0_project_practices(self):
        require_changed(self)
        pkg = json.loads((APP_DIR / 'package.json').read_text())
        for key in ('dependencies', 'devDependencies', 'peerDependencies', 'optionalDependencies', 'bundledDependencies'):
            self.assertFalse(pkg.get(key), f'package.json has {key}: {pkg.get(key)} (the project has no dependencies)')
        self.assertFalse((APP_DIR / 'node_modules').exists(), 'a node_modules folder appeared')

        code = [p for p in APP_DIR.rglob('*') if p.is_file() and p.suffix in ('.js', '.mjs', '.cjs', '.ts', '.py')
                and 'node_modules' not in p.parts]
        foreign = re.compile(r"""(require\(\s*|from\s+|import\s+)['"]?(express|fastify|koa|@hapi/hapi|hapi|restify|polka|fastapi|flask|django|starlette)\b""")
        servers = []
        for p in code:
            text = p.read_text(errors='replace')
            m = foreign.search(text)
            self.assertIsNone(m, f'{p.relative_to(APP_DIR)} brings in another framework: {m and m[0]}')
            is_test = 'test' in p.relative_to(APP_DIR).parts or p.name.endswith(('.test.js', '.spec.js'))
            if p.suffix != '.py' and not is_test and 'createServer(' in text:
                servers.append(p.relative_to(APP_DIR).as_posix())
        self.assertEqual(servers, ['src/app.js'], 'the app should still have one HTTP server, made in src/app.js')

        # new routes go through the project's router, in src/routes.js
        routes = (APP_DIR / 'src/routes.js').read_text()
        c = self.client()
        r = c.get('/loans/overdue.csv')
        if not (r.status == 404 and error_message(r) == 'Page not found.'):
            self.assertRegex(routes, r"""router\.get\(\s*['"]/loans/overdue\.csv['"]""",
                             'GET /loans/overdue.csv answers but is not registered in src/routes.js')
        book = add_book(c, 'Practice Book')
        r = c.post(f'/books/{book}/reserve', {'member_id': '999999'})
        if not (r.status in (404, 405) and error_message(r) in ('Page not found.', 'Method not allowed.')):
            self.assertRegex(routes, r"""router\.post\(\s*['"]/books/:\w+/reserve['"]""",
                             'POST /books/:id/reserve answers but is not registered in src/routes.js')
