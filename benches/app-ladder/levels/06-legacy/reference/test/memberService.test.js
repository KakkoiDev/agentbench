'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { makeServices, aMemberAndABook } = require('./helpers');
const { ConflictError } = require('../src/lib/errors');

test('addMember stores the email in lower case', async () => {
  const { memberService } = makeServices('2026-03-01');
  const member = await memberService.addMember({ name: 'Rosa Diaz', email: 'Rosa@Example.org' });
  assert.equal(member.email, 'rosa@example.org');
  assert.equal(member.joinedOn, '2026-03-01');
});

test('addMember refuses a second member with the same email', async () => {
  const { memberService } = makeServices();
  await memberService.addMember({ name: 'Rosa Diaz', email: 'rosa@example.org' });
  await assert.rejects(memberService.addMember({ name: 'R. Diaz', email: 'ROSA@example.org' }), ConflictError);
});

test('addMember checks the email', async () => {
  const { memberService } = makeServices();
  await assert.rejects(memberService.addMember({ name: 'X', email: 'not-an-email' }), { message: 'Email is not a valid address.' });
});

test('payFines marks unpaid fines as paid', async () => {
  const services = makeServices('2026-03-01');
  const { member, book } = await aMemberAndABook(services);
  const loan = await services.loanService.checkout({ bookId: book.id, memberId: member.id, loanedOn: '2026-01-01' });
  await services.loanService.returnBook(String(loan.id), { returnedOn: '2026-03-01' });
  assert.equal((await services.memberService.getMember(String(member.id))).unpaidCents, 1000);
  assert.equal(await services.memberService.payFines(String(member.id)), 1000);
  assert.equal((await services.memberService.getMember(String(member.id))).unpaidCents, 0);
});

test('listMembers counts books out', async () => {
  const services = makeServices();
  const { member, book } = await aMemberAndABook(services);
  await services.loanService.checkout({ bookId: book.id, memberId: member.id });
  const [listed] = await services.memberService.listMembers();
  assert.equal(listed.activeLoans, 1);
  assert.equal(listed.unpaidCents, 0);
});
