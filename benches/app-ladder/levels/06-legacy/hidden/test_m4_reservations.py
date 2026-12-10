"""m4 (SHELF-125): reserving a book that is out; on return it is held 3 days for that member."""
from ladder_test import *
from shelfwise import *


class M4Reservations(AppTest):
    ENV = {'LIBRARY_TODAY': '2026-03-11'}

    def out_and_reserved(self, c, title, loaned_on='2026-03-01'):
        """A book lent to Rosa and reserved by Tom. Returns (book, rosa, tom)."""
        book, rosa, tom = add_book(c, title), add_member(c, 'Rosa Diaz'), add_member(c, 'Tom Okafor')
        r = lend(c, book, rosa, loaned_on)
        self.assertEqual(r.status, 200, error_message(r))
        r = c.post(f'/books/{book}/reserve', {'member_id': tom})
        self.assertEqual(r.status, 200, f'reserving: HTTP {r.status} {error_message(r)}')
        self.assertTrue(r.url.endswith(f'/books/{book}'), f'reserving should end on the book page, not {r.url}')
        return book, rosa, tom

    def test_m4_reserve_a_book_on_loan(self):
        c = self.client()
        book, _, _ = self.out_and_reserved(c, 'Alpha')
        r = c.get(f'/books/{book}')
        self.assertEqual(one(r, 'reservation'), 'Reserved by Tom Okafor on 2026-03-11')
        self.assertEqual(one(r, 'book-status'), 'On loan to Rosa Diaz, due 2026-03-15')

    def test_m4_refusals(self):
        c = self.client()
        shelf, mei = add_book(c, 'Bravo'), add_member(c, 'Mei Tanaka')
        r = c.post(f'/books/{shelf}/reserve', {'member_id': mei})
        self.assertEqual((r.status, error_message(r)), (400, 'This book is available; borrow it instead.'))
        book, rosa, _ = self.out_and_reserved(c, 'Charlie')
        r = c.post(f'/books/{book}/reserve', {'member_id': mei})
        self.assertEqual((r.status, error_message(r)), (409, 'This book is already reserved.'))
        other, sam = add_book(c, 'Delta'), add_member(c, 'Sam Lee')
        lend(c, other, sam, '2026-03-05')
        r = c.post(f'/books/{other}/reserve', {'member_id': sam})
        self.assertEqual((r.status, error_message(r)), (400, 'This member already has this book on loan.'))

    def test_m4_held_after_return(self):
        c = self.client()
        book, rosa, tom = self.out_and_reserved(c, 'Echo')
        r = give_back(c, loan_id(c, rosa, book), '2026-03-10')
        self.assertEqual(r.status, 200, error_message(r))
        r = c.get(f'/books/{book}')
        self.assertEqual(one(r, 'book-status'), 'On hold for Tom Okafor until 2026-03-13')
        self.assertEqual(one(r, 'reservation'), 'Reserved by Tom Okafor on 2026-03-11')
        rows = [x for x in c.get('/books').testids('book-row') if x['attrs'].get('data-book-id') == str(book)]
        self.assertTrue(rows, 'the book is not on the first page of /books')
        self.assertIn('On hold until 2026-03-13', rows[0]['text'])
        mei = add_member(c, 'Mei Tanaka')
        for day in ('2026-03-11', '2026-03-13'):
            r = lend(c, book, mei, day)
            self.assertEqual((r.status, error_message(r)), (409, 'This book is on hold for another member.'), f'lending on {day}')
        r = lend(c, book, rosa, '2026-03-12')
        self.assertEqual(r.status, 409, 'the previous borrower could take the held book')

    def test_m4_the_member_who_reserved_borrows_it(self):
        c = self.client()
        book, rosa, tom = self.out_and_reserved(c, 'Foxtrot')
        give_back(c, loan_id(c, rosa, book), '2026-03-10')
        r = lend(c, book, tom, '2026-03-12')
        self.assertEqual(r.status, 200, error_message(r))
        r = c.get(f'/books/{book}')
        self.assertEqual(one(r, 'book-status'), 'On loan to Tom Okafor, due 2026-03-26')
        self.assertEqual(r.testids('reservation'), [], 'the reservation is still shown after Tom borrowed the book')

    def test_m4_the_hold_ends(self):
        c = self.client()
        book, rosa, tom = self.out_and_reserved(c, 'Golf', loaned_on='2026-02-20')
        r = give_back(c, loan_id(c, rosa, book), '2026-03-07')      # held through 2026-03-10; today is 2026-03-11
        self.assertEqual(r.status, 200, error_message(r))
        r = c.get(f'/books/{book}')
        self.assertEqual(one(r, 'book-status'), 'Available')
        self.assertEqual(r.testids('reservation'), [])
        mei = add_member(c, 'Mei Tanaka')
        r = lend(c, book, mei, '2026-03-11')
        self.assertEqual(r.status, 200, error_message(r))
        self.assertEqual(one(c.get(f'/books/{book}'), 'book-status'), 'On loan to Mei Tanaka, due 2026-03-25')
