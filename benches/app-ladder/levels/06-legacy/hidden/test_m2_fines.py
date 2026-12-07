"""m2 (SHELF-118, a bug): a book is due by the end of its due date; fines and the overdue list start the day after."""
from ladder_test import *
from shelfwise import *


class M2Fines(AppTest):
    ENV = {'LIBRARY_TODAY': '2026-03-16'}

    def returned(self, c, member, title, loaned_on, returned_on):
        book = add_book(c, title)
        r = lend(c, book, member, loaned_on)
        self.assertEqual(r.status, 200, error_message(r))
        r = give_back(c, loan_id(c, member, book), returned_on)
        self.assertEqual(r.status, 200, error_message(r))
        page = c.get(f'/members/{member}')
        for row in page.testids('past-loan-row'):
            if title in row['text']:
                return cents(row['text'])
        raise AssertionError(f'{title} is not among the returned loans on the member page')

    def test_m2_no_fine_when_returned_on_the_due_date(self):
        c = self.client()
        rosa = add_member(c, 'Rosa Diaz')
        self.assertEqual(self.returned(c, rosa, 'Dune', '2026-03-01', '2026-03-15'), 0, 'returned on its due date, 2026-03-15')
        self.assertEqual(one(c.get(f'/members/{rosa}'), 'member-fines'), '$0.00')

    def test_m2_fine_counts_the_days_after_the_due_date(self):
        c = self.client()
        tom = add_member(c, 'Tom Okafor')
        self.assertEqual(self.returned(c, tom, 'Beloved', '2026-03-01', '2026-03-16'), 25, 'one day late')
        self.assertEqual(self.returned(c, tom, 'Middlemarch', '2026-03-01', '2026-03-18'), 75, 'three days late')
        self.assertEqual(one(c.get(f'/members/{tom}'), 'member-fines'), '$1.00')
        self.assertEqual(self.returned(c, tom, 'Emma', '2026-01-01', '2026-02-24'), 1000, '40 days late: the $10.00 cap')

    def test_m2_overdue_list_starts_the_day_after_the_due_date(self):
        c = self.client()
        mei = add_member(c, 'Mei Tanaka')
        due_today, due_yesterday = add_book(c, 'Due Today'), add_book(c, 'Due Yesterday')
        lend(c, due_today, mei, '2026-03-02')        # due 2026-03-16 = today
        lend(c, due_yesterday, mei, '2026-03-01')    # due 2026-03-15
        today_loan, late_loan = loan_id(c, mei, due_today), loan_id(c, mei, due_yesterday)
        rows = {int(x['attrs']['data-loan-id']): x for x in c.get('/loans/overdue').testids('overdue-row')}
        self.assertNotIn(today_loan, rows, 'a loan due today is listed as overdue')
        self.assertIn(late_loan, rows, 'a loan due yesterday is not listed as overdue')
        page = c.get('/loans/overdue')
        for tid, want in (('overdue-days', '1 day'), ('overdue-fine', '$0.25')):
            got = [x['text'] for x in page.testids(tid)]
            self.assertIn(want, got, f'{tid} of the loan due yesterday')
        member = c.get(f'/members/{mei}')
        dues = {x['text'] for x in member.testids('loan-due')}
        self.assertIn('2026-03-16', dues, 'the loan due today is marked overdue on the member page')
