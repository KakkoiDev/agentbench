"""m3 (SHELF-121): GET /loans/overdue.csv, exact format (RFC 4180 quoting, CRLF)."""
from ladder_test import *
from shelfwise import *

HEADER = 'loan_id,book_title,isbn,member_name,member_email,loaned_on,due_on\r\n'


class M3Csv(AppTest):
    maxDiff = None
    ENV = {'LIBRARY_TODAY': '2026-03-20'}

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        try:
            cls.seed()
        except BaseException:
            cls.tearDownClass()      # unittest skips tearDownClass when setUpClass fails
            raise

    @classmethod
    def seed(cls):
        c = Client(cls.app.url)
        rosa = add_member(c, 'Rosa Diaz', 'rosa@example.org')
        pat = add_member(c, "O'Brien, Pat", 'pat@example.org')
        old = add_book(c, 'Middlemarch', 'George Eliot')
        lend(c, old, rosa, '2026-02-01')                       # returned: never in the CSV
        give_back(c, loan_id(c, rosa, old), '2026-03-01')
        dune = add_book(c, 'Dune', 'Frank Herbert', isbn='9780441172719')
        eats = add_book(c, 'Eats, Shoots & Leaves', 'Lynne Truss', isbn='978-1-59240-087-4')
        best = add_book(c, 'The "Best" Of, Vol. 2', 'Various')
        emma = add_book(c, 'Emma', 'Jane Austen')
        for book, member, day in ((dune, rosa, '2026-03-04'), (eats, pat, '2026-02-20'), (best, rosa, '2026-03-04'),
                                  (emma, pat, '2026-03-10')):     # due 03-18, 03-06, 03-18, 03-24
            r = lend(c, book, member, day)
            assert r.status == 200, error_message(r)
        cls.ids = {'dune': loan_id(c, rosa, dune), 'eats': loan_id(c, pat, eats), 'best': loan_id(c, rosa, best)}
        cls.lines = {
            'eats': f'{cls.ids["eats"]},"Eats, Shoots & Leaves",9781592400874,"O\'Brien, Pat",pat@example.org,2026-02-20,2026-03-06\r\n',
            'dune': f'{cls.ids["dune"]},Dune,9780441172719,Rosa Diaz,rosa@example.org,2026-03-04,2026-03-18\r\n',
            'best': f'{cls.ids["best"]},"The ""Best"" Of, Vol. 2",,Rosa Diaz,rosa@example.org,2026-03-04,2026-03-18\r\n',
        }

    def test_m3_csv_headers(self):
        r = self.client().get('/loans/overdue.csv')
        self.assertEqual(r.status, 200)
        self.assertEqual((header(r, 'Content-Type') or '').lower().replace(' ', ''), 'text/csv;charset=utf-8')
        self.assertEqual(header(r, 'Content-Disposition'), 'attachment; filename="overdue-2026-03-20.csv"')

    def test_m3_csv_content_is_exact(self):
        r = self.client().get('/loans/overdue.csv')
        self.assertEqual(r.status, 200)
        self.assertEqual(r.text, HEADER + self.lines['eats'] + self.lines['dune'] + self.lines['best'])

    def test_m3_csv_for_a_given_day(self):
        c = self.client()
        r = c.get('/loans/overdue.csv?on=2026-03-10')
        self.assertEqual(r.status, 200)
        self.assertEqual(header(r, 'Content-Disposition'), 'attachment; filename="overdue-2026-03-10.csv"')
        self.assertEqual(r.text, HEADER + self.lines['eats'])
        r = c.get('/loans/overdue.csv?on=2026-03-01')
        self.assertEqual((r.status, r.text), (200, HEADER))

    def test_m3_csv_bad_date(self):
        r = self.client().get('/loans/overdue.csv?on=2026-02-30')
        self.assertEqual((r.status, error_message(r)), (400, 'Invalid date: 2026-02-30'))

    def test_m3_overdue_page_links_to_the_csv(self):
        r = self.client().get('/loans/overdue')
        self.assertRegex(r.text, r'href="[^"]*/loans/overdue\.csv[^"]*"')
