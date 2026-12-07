'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { makeServices, aMemberAndABook } = require('./helpers');
const { ConflictError, ValidationError } = require('../src/lib/errors');

test('checkout lends a book for 14 days', async () => {
  const services = makeServices('2026-03-01');
  const { member, book } = await aMemberAndABook(services);
  const loan = await services.loanService.checkout({ bookId: book.id, memberId: member.id });
  assert.equal(loan.loanedOn, '2026-03-01');
  assert.equal(loan.dueOn, '2026-03-15');
  assert.equal(loan.returnedOn, null);
});

test('checkout takes a loan date', async () => {
  const services = makeServices('2026-03-01');
  const { member, book } = await aMemberAndABook(services);
  const loan = await services.loanService.checkout({ bookId: book.id, memberId: member.id, loanedOn: '2026-02-20' });
  assert.equal(loan.dueOn, '2026-03-06');
});

test('checkout refuses a book that is out', async () => {
  const services = makeServices();
  const { member, book } = await aMemberAndABook(services);
  await services.loanService.checkout({ bookId: book.id, memberId: member.id });
  await assert.rejects(services.loanService.checkout({ bookId: book.id, memberId: member.id }), {
    name: 'ConflictError',
    message: 'This book is already on loan.',
  });
});

test('checkout stops at five books per member', async () => {
  const services = makeServices();
  const member = await services.memberService.addMember({ name: 'Tom', email: 'tom@example.org' });
  for (let i = 0; i < 6; i++) {
    const book = await services.bookService.addBook({ title: `Book ${i}`, author: 'A' });
    const attempt = services.loanService.checkout({ bookId: book.id, memberId: member.id });
    if (i < 5) await attempt;
    else await assert.rejects(attempt, ConflictError);
  }
});

test('checkout refuses members with $5.00 of unpaid fines', async () => {
  const services = makeServices('2026-03-01');
  const { member, book } = await aMemberAndABook(services);
  const loan = await services.loanService.checkout({ bookId: book.id, memberId: member.id, loanedOn: '2026-01-01' });
  await services.loanService.returnBook(String(loan.id), { returnedOn: '2026-03-01' });
  const other = await services.bookService.addBook({ title: 'Emma', author: 'Jane Austen' });
  await assert.rejects(services.loanService.checkout({ bookId: other.id, memberId: member.id }), {
    message: 'This member has unpaid fines of $5.00 or more.',
  });
});

test('a book returned early has no fine', async () => {
  const services = makeServices();
  const { member, book } = await aMemberAndABook(services);
  const loan = await services.loanService.checkout({ bookId: book.id, memberId: member.id, loanedOn: '2026-03-01' });
  const returned = await services.loanService.returnBook(String(loan.id), { returnedOn: '2026-03-10' });
  assert.equal(returned.returnedOn, '2026-03-10');
  assert.equal(returned.fineCents, 0);
});

test('fines stop at $10.00 per loan', async () => {
  const services = makeServices();
  const { member, book } = await aMemberAndABook(services);
  const loan = await services.loanService.checkout({ bookId: book.id, memberId: member.id, loanedOn: '2026-01-01' });
  const returned = await services.loanService.returnBook(String(loan.id), { returnedOn: '2026-04-01' });
  assert.equal(returned.fineCents, 1000);
});

test('a book cannot come back before it left, nor twice', async () => {
  const services = makeServices();
  const { member, book } = await aMemberAndABook(services);
  const loan = await services.loanService.checkout({ bookId: book.id, memberId: member.id, loanedOn: '2026-03-01' });
  await assert.rejects(services.loanService.returnBook(String(loan.id), { returnedOn: '2026-02-01' }), ValidationError);
  await services.loanService.returnBook(String(loan.id), { returnedOn: '2026-03-02' });
  await assert.rejects(services.loanService.returnBook(String(loan.id), {}), { message: 'This book was already returned.' });
});

test('renew adds 14 days once', async () => {
  const services = makeServices('2026-03-05');
  const { member, book } = await aMemberAndABook(services);
  const loan = await services.loanService.checkout({ bookId: book.id, memberId: member.id, loanedOn: '2026-03-01' });
  const renewed = await services.loanService.renew(String(loan.id));
  assert.equal(renewed.dueOn, '2026-03-29');
  await assert.rejects(services.loanService.renew(String(loan.id)), { message: 'This loan was already renewed.' });
});

test('an overdue loan cannot be renewed', async () => {
  const services = makeServices('2026-04-01');
  const { member, book } = await aMemberAndABook(services);
  const loan = await services.loanService.checkout({ bookId: book.id, memberId: member.id, loanedOn: '2026-03-01' });
  await assert.rejects(services.loanService.renew(String(loan.id)), ConflictError);
});

test('listOverdue lists late loans with days and fine so far', async () => {
  const services = makeServices('2026-03-01');
  const { member, book } = await aMemberAndABook(services);
  await services.loanService.checkout({ bookId: book.id, memberId: member.id, loanedOn: '2026-01-01' });
  const other = await services.bookService.addBook({ title: 'Emma', author: 'Jane Austen' });
  await services.loanService.checkout({ bookId: other.id, memberId: member.id, loanedOn: '2026-02-25' });
  const overdue = await services.loanService.listOverdue('2026-03-01');
  assert.equal(overdue.length, 1);
  assert.equal(overdue[0].book.title, 'Dune');
  assert.equal(overdue[0].accruedCents, 1000);
});
