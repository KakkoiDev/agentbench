'use strict';

/**
 * The catalogue: adding books, listing them, one book with its status.
 */

const { NotFoundError, ValidationError } = require('../lib/errors');
const validate = require('../lib/validate');

const PAGE_SIZE = 10;

function byTitle(a, b) {
  return a.title.localeCompare(b.title, 'en', { sensitivity: 'base' }) || a.id - b.id;
}

function createBookService({ bookRepository, loanRepository, memberRepository, reservationService, clock }) {
  /**
   * Where the book is now: { code: 'available' }, { code: 'on_loan', loan, member }
   * or { code: 'on_hold', member, holdUntil } (back, kept for whoever reserved it).
   */
  async function statusOf(book) {
    const loan = await loanRepository.findActiveByBook(book.id);
    if (!loan) {
      const reservation = await reservationService.currentFor(book.id, clock.today());
      if (reservation && reservation.holdUntil) {
        const holder = await memberRepository.findById(reservation.memberId);
        return { code: 'on_hold', member: holder, holdUntil: reservation.holdUntil };
      }
      return { code: 'available' };
    }
    const member = await memberRepository.findById(loan.memberId);
    return { code: 'on_loan', loan, member };
  }

  async function listBooks() {
    const books = await bookRepository.findAll();
    books.sort(byTitle);
    const out = [];
    for (const book of books) {
      out.push({ ...book, status: await statusOf(book) });
    }
    return out;
  }

  /**
   * Books whose title or author contains `q` (any case), by title, PAGE_SIZE a page.
   * A page that is not a positive number is page 1; past the end is the last page.
   */
  async function searchBooks({ q, page }) {
    const query = String(q || '').trim();
    const needle = query.toLowerCase();
    const books = (await bookRepository.findAll())
      .filter((b) => !needle || b.title.toLowerCase().includes(needle) || b.author.toLowerCase().includes(needle))
      .sort(byTitle);
    const pages = Math.max(1, Math.ceil(books.length / PAGE_SIZE));
    const asked = /^\d+$/.test(String(page || '')) ? Number(page) : 1;
    const current = Math.min(Math.max(asked, 1), pages);
    const out = [];
    for (const book of books.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE)) {
      out.push({ ...book, status: await statusOf(book) });
    }
    return { books: out, q: query, page: current, pages, total: books.length };
  }

  async function getBook(id) {
    const book = await bookRepository.findById(validate.id(id, 'book'));
    if (!book) throw new NotFoundError('No such book.');
    const loans = await loanRepository.findByBook(book.id);
    const history = [];
    for (const loan of loans.sort((a, b) => b.id - a.id)) {
      history.push({ ...loan, member: await memberRepository.findById(loan.memberId) });
    }
    const reservation = await reservationService.forBookPage(book.id);
    return { ...book, status: await statusOf(book), history, reservation };
  }

  async function addBook(input) {
    const book = {
      title: validate.requiredText(input.title, 'Title'),
      author: validate.requiredText(input.author, 'Author'),
      isbn: validate.optionalText(input.isbn, 20).replace(/[\s-]/g, ''),
      year: validate.optionalYear(input.year),
      addedOn: clock.today(),
    };
    if (book.isbn && !/^(\d{9}[\dX]|\d{13})$/.test(book.isbn)) {
      throw new ValidationError('ISBN must have 10 or 13 digits.');
    }
    return bookRepository.insert(book);
  }

  async function updateBook(id, input) {
    const book = await bookRepository.findById(validate.id(id, 'book'));
    if (!book) throw new NotFoundError('No such book.');
    return bookRepository.update(book.id, {
      title: validate.requiredText(input.title, 'Title'),
      author: validate.requiredText(input.author, 'Author'),
      year: validate.optionalYear(input.year),
    });
  }

  return { listBooks, searchBooks, getBook, addBook, updateBook, statusOf };
}

module.exports = { createBookService, byTitle, PAGE_SIZE };
