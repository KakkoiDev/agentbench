'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { makeServices, aMemberAndABook } = require('./helpers');

/** Rosa has the book (lent on 2026-03-01); Tom is the second member. */
async function lentToRosa(today = '2026-03-05') {
  const services = makeServices(today);
  const { member: rosa, book } = await aMemberAndABook(services);
  const tom = await services.memberService.addMember({ name: 'Tom Okafor', email: 'tom@example.org' });
  const loan = await services.loanService.checkout({ bookId: book.id, memberId: rosa.id, loanedOn: '2026-03-01' });
  return { services, rosa, tom, book, loan };
}

test('a member can reserve a book that is out', async () => {
  const { services, tom, book } = await lentToRosa();
  const reservation = await services.reservationService.reserve({ bookId: String(book.id), memberId: String(tom.id) });
  assert.equal(reservation.reservedOn, '2026-03-05');
  assert.equal((await services.bookService.getBook(String(book.id))).reservation.member.name, 'Tom Okafor');
});

test('a book on the shelf cannot be reserved', async () => {
  const services = makeServices();
  const { member, book } = await aMemberAndABook(services);
  await assert.rejects(services.reservationService.reserve({ bookId: book.id, memberId: member.id }), {
    name: 'ValidationError',
    message: 'This book is available; borrow it instead.',
  });
});

test('a book has one reservation at a time, and not by its borrower', async () => {
  const { services, rosa, tom, book } = await lentToRosa();
  await assert.rejects(services.reservationService.reserve({ bookId: book.id, memberId: rosa.id }), {
    message: 'This member already has this book on loan.',
  });
  await services.reservationService.reserve({ bookId: book.id, memberId: tom.id });
  const mei = await services.memberService.addMember({ name: 'Mei Tanaka', email: 'mei@example.org' });
  await assert.rejects(services.reservationService.reserve({ bookId: book.id, memberId: mei.id }), {
    name: 'ConflictError',
    message: 'This book is already reserved.',
  });
});

test('a returned reserved book is held for 3 days for the member who reserved it', async () => {
  const { services, rosa, tom, book, loan } = await lentToRosa('2026-03-11');
  await services.reservationService.reserve({ bookId: book.id, memberId: tom.id });
  await services.loanService.returnBook(String(loan.id), { returnedOn: '2026-03-10' });
  const status = (await services.bookService.getBook(String(book.id))).status;
  assert.deepEqual([status.code, status.member.name, status.holdUntil], ['on_hold', 'Tom Okafor', '2026-03-13']);
  await assert.rejects(services.loanService.checkout({ bookId: book.id, memberId: rosa.id, loanedOn: '2026-03-13' }), {
    name: 'ConflictError',
    message: 'This book is on hold for another member.',
  });
  await services.loanService.checkout({ bookId: book.id, memberId: tom.id, loanedOn: '2026-03-12' });
  assert.equal((await services.bookService.getBook(String(book.id))).reservation, null);
});

test('after the hold anyone can borrow the book', async () => {
  const { services, rosa, tom, book, loan } = await lentToRosa('2026-03-14');
  await services.reservationService.reserve({ bookId: book.id, memberId: tom.id });
  await services.loanService.returnBook(String(loan.id), { returnedOn: '2026-03-10' });
  assert.equal((await services.bookService.getBook(String(book.id))).status.code, 'available');
  const again = await services.loanService.checkout({ bookId: book.id, memberId: rosa.id, loanedOn: '2026-03-14' });
  assert.equal(again.memberId, rosa.id);
});
