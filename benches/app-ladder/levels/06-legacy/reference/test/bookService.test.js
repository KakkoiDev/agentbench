'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { makeServices, aMemberAndABook } = require('./helpers');
const { ValidationError, NotFoundError } = require('../src/lib/errors');

test('addBook stores a cleaned-up book', async () => {
  const { bookService } = makeServices('2026-03-01');
  const book = await bookService.addBook({ title: '  Dune ', author: 'Frank Herbert', isbn: '978-0-441-17271-9', year: '1965' });
  assert.equal(book.title, 'Dune');
  assert.equal(book.isbn, '9780441172719');
  assert.equal(book.year, 1965);
  assert.equal(book.addedOn, '2026-03-01');
});

test('addBook requires a title and an author', async () => {
  const { bookService } = makeServices();
  await assert.rejects(bookService.addBook({ title: '', author: 'X' }), { name: 'ValidationError', message: 'Title is required.' });
  await assert.rejects(bookService.addBook({ title: 'X' }), ValidationError);
});

test('addBook rejects a malformed ISBN', async () => {
  const { bookService } = makeServices();
  await assert.rejects(bookService.addBook({ title: 'X', author: 'Y', isbn: '12345' }), { message: 'ISBN must have 10 or 13 digits.' });
});

test('listBooks sorts by title, ignoring case', async () => {
  const { bookService } = makeServices();
  for (const title of ['middlemarch', 'Beloved', 'Dune']) {
    await bookService.addBook({ title, author: 'A' });
  }
  const books = await bookService.listBooks();
  assert.deepEqual(books.map((b) => b.title), ['Beloved', 'Dune', 'middlemarch']);
  assert.equal(books[0].status.code, 'available');
});

test('getBook shows who has the book', async () => {
  const services = makeServices('2026-03-01');
  const { member, book } = await aMemberAndABook(services);
  await services.loanService.checkout({ bookId: book.id, memberId: member.id });
  const shown = await services.bookService.getBook(String(book.id));
  assert.equal(shown.status.code, 'on_loan');
  assert.equal(shown.status.member.name, 'Rosa Diaz');
  assert.equal(shown.history.length, 1);
});

test('getBook of an unknown id is a NotFoundError', async () => {
  const { bookService } = makeServices();
  await assert.rejects(bookService.getBook('99'), NotFoundError);
  await assert.rejects(bookService.getBook('abc'), NotFoundError);
});

test('updateBook changes title, author and year', async () => {
  const { bookService } = makeServices();
  const book = await bookService.addBook({ title: 'Dun', author: 'Herbert' });
  const updated = await bookService.updateBook(String(book.id), { title: 'Dune', author: 'Frank Herbert', year: '1965' });
  assert.equal(updated.title, 'Dune');
  assert.equal(updated.year, 1965);
});

/** Adds `count` books titled 'Book 01', 'Book 02', ... */
async function manyBooks(bookService, count) {
  for (let i = 1; i <= count; i++) {
    await bookService.addBook({ title: `Book ${String(i).padStart(2, '0')}`, author: 'Anon' });
  }
}

test('searchBooks matches title or author, ignoring case', async () => {
  const { bookService } = makeServices();
  await bookService.addBook({ title: 'The Hobbit', author: 'J. R. R. Tolkien' });
  await bookService.addBook({ title: 'Tolkien: A Biography', author: 'Humphrey Carpenter' });
  await bookService.addBook({ title: 'Dune', author: 'Frank Herbert' });
  const found = await bookService.searchBooks({ q: '  TOLKIEN ' });
  assert.deepEqual(found.books.map((b) => b.title), ['The Hobbit', 'Tolkien: A Biography']);
  assert.equal(found.q, 'TOLKIEN');
  assert.equal(found.total, 2);
});

test('searchBooks pages ten books at a time', async () => {
  const { bookService } = makeServices();
  await manyBooks(bookService, 23);
  const first = await bookService.searchBooks({});
  assert.deepEqual([first.books.length, first.page, first.pages, first.total], [10, 1, 3, 23]);
  const last = await bookService.searchBooks({ page: '3' });
  assert.deepEqual(last.books.map((b) => b.title), ['Book 21', 'Book 22', 'Book 23']);
});

test('searchBooks clamps the page number', async () => {
  const { bookService } = makeServices();
  await manyBooks(bookService, 12);
  assert.equal((await bookService.searchBooks({ page: '9' })).page, 2);
  assert.equal((await bookService.searchBooks({ page: '0' })).page, 1);
  assert.equal((await bookService.searchBooks({ page: 'two' })).page, 1);
  assert.equal((await bookService.searchBooks({ q: 'nothing' })).pages, 1);
});
