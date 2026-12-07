'use strict';

/**
 * The catalogue: adding books, listing them, one book with its status.
 */

const { NotFoundError, ValidationError } = require('../lib/errors');
const validate = require('../lib/validate');

function byTitle(a, b) {
  return a.title.localeCompare(b.title, 'en', { sensitivity: 'base' }) || a.id - b.id;
}

function createBookService({ bookRepository, loanRepository, memberRepository, clock }) {
  /** Where the book is now: { code: 'available' } or { code: 'on_loan', loan, member }. */
  async function statusOf(book) {
    const loan = await loanRepository.findActiveByBook(book.id);
    if (!loan) return { code: 'available' };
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

  async function getBook(id) {
    const book = await bookRepository.findById(validate.id(id, 'book'));
    if (!book) throw new NotFoundError('No such book.');
    const loans = await loanRepository.findByBook(book.id);
    const history = [];
    for (const loan of loans.sort((a, b) => b.id - a.id)) {
      history.push({ ...loan, member: await memberRepository.findById(loan.memberId) });
    }
    return { ...book, status: await statusOf(book), history };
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

  return { listBooks, getBook, addBook, updateBook, statusOf };
}

module.exports = { createBookService, byTitle };
