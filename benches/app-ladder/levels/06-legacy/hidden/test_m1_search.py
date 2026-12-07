"""m1 (SHELF-112): search the catalogue by title or author, 10 books a page."""
import urllib.parse

from ladder_test import *
from shelfwise import *

TOLKIEN = [('The Hobbit', 'J. R. R. Tolkien'), ('The Silmarillion', 'J. R. R. Tolkien'), ('Tolkien and the Great War', 'John Garth')]


class M1Search(AppTest):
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
        for title, author in [('Dune', 'Frank Herbert'), *TOLKIEN]:
            add_book(c, title, author)
        for i in range(21, 0, -1):
            add_book(c, f'Atlas {i:02d}', 'Anon Writer')
        cls.all_titles = sorted([f'Atlas {i:02d}' for i in range(1, 22)] + ['Dune'] + [t for t, _ in TOLKIEN])

    def titles(self, r):
        return [x['text'] for x in r.testids('book-title')]

    def follow(self, c, r, tid):
        links = r.testids(tid)
        self.assertTrue(links, f'no data-testid="{tid}" link on {r.url}')
        href = links[0]['attrs'].get('href', '')
        return c.get(urllib.parse.urljoin('/books', href) if not href.startswith('/') else href)

    def test_m1_search_matches_title_or_author_any_case(self):
        c = self.client()
        r = c.get('/books?q=' + urllib.parse.quote('  tOLKIEN '))
        self.assertEqual(r.status, 200)
        self.assertEqual(self.titles(r), [t for t, _ in TOLKIEN])
        self.assertEqual(one(r, 'result-count'), '3 books')
        self.assertEqual(len(r.testids('book-row')), 3)
        self.assertEqual(r.testids('search-input')[0]['attrs'].get('name'), 'q')
        self.assertEqual(r.testids('search-input')[0]['text'].strip().lower(), 'tolkien')
        r = c.get('/books?q=herb')
        self.assertEqual((self.titles(r), one(r, 'result-count')), (['Dune'], '1 book'))

    def test_m1_ten_books_a_page(self):
        c = self.client()
        r = c.get('/books')
        self.assertEqual((one(r, 'page-info'), one(r, 'result-count')), ('Page 1 of 3', '25 books'))
        self.assertEqual(len(r.testids('book-row')), 10)
        self.assertFalse(r.testids('prev-page'), 'page 1 has a previous-page link')
        seen = self.titles(r)
        r = self.follow(c, r, 'next-page')
        self.assertEqual(one(r, 'page-info'), 'Page 2 of 3')
        seen += self.titles(r)
        r = self.follow(c, r, 'next-page')
        self.assertEqual(one(r, 'page-info'), 'Page 3 of 3')
        self.assertFalse(r.testids('next-page'), 'the last page has a next-page link')
        self.assertEqual(len(r.testids('book-row')), 5)
        seen += self.titles(r)
        self.assertEqual(seen, self.all_titles, 'the pages together are not every book, by title')

    def test_m1_pages_keep_the_search(self):
        c = self.client()
        r = c.get('/books?q=atlas')
        self.assertEqual((one(r, 'page-info'), one(r, 'result-count')), ('Page 1 of 3', '21 books'))
        r = self.follow(c, r, 'next-page')
        self.assertEqual(one(r, 'page-info'), 'Page 2 of 3')
        self.assertEqual(self.titles(r), [f'Atlas {i:02d}' for i in range(11, 21)])
        r = self.follow(c, r, 'next-page')
        self.assertEqual(self.titles(r), ['Atlas 21'])
        r = self.follow(c, r, 'prev-page')
        self.assertEqual(one(r, 'page-info'), 'Page 2 of 3')

    def test_m1_page_numbers_out_of_range(self):
        c = self.client()
        self.assertEqual(one(c.get('/books?page=99'), 'page-info'), 'Page 3 of 3')
        self.assertEqual(self.titles(c.get('/books?page=99')), self.all_titles[20:])
        for bad in ('0', '-1', 'two', ''):
            r = c.get('/books?page=' + bad)
            self.assertEqual(r.status, 200, f'page={bad!r}')
            self.assertEqual(one(r, 'page-info'), 'Page 1 of 3', f'page={bad!r}')

    def test_m1_no_results(self):
        c = self.client()
        r = c.get('/books?q=zzz')
        self.assertEqual(r.status, 200)
        self.assertEqual(one(r, 'no-results'), 'No books match "zzz".')
        self.assertEqual(r.testids('book-row'), [])
        self.assertEqual((one(r, 'result-count'), one(r, 'page-info')), ('0 books', 'Page 1 of 1'))
        self.assertFalse(r.testids('next-page') or r.testids('prev-page'))
