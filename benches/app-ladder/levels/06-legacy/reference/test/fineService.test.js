'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { createFineService } = require('../src/services/fineService');

const fines = createFineService();
const loan = { dueOn: '2026-03-15', returnedOn: null };

test('a book returned on its due date is on time', () => {
  assert.equal(fines.daysOverdue('2026-03-15', '2026-03-15'), 0);
  assert.equal(fines.fineFor(loan, '2026-03-15'), 0);
  assert.equal(fines.isOverdue(loan, '2026-03-15'), false);
});

test('a loan is overdue from the day after its due date', () => {
  assert.equal(fines.daysOverdue('2026-03-15', '2026-03-16'), 1);
  assert.equal(fines.isOverdue(loan, '2026-03-16'), true);
});

test('the fine is 25 cents for each day after the due date', () => {
  assert.equal(fines.fineFor(loan, '2026-03-16'), 25);
  assert.equal(fines.fineFor(loan, '2026-03-17'), 50);
  assert.equal(fines.fineFor(loan, '2026-03-18'), 75);
});

test('the fine stops at $10.00 after 40 days', () => {
  assert.equal(fines.fineFor(loan, '2026-04-24'), 1000);
  assert.equal(fines.fineFor(loan, '2026-04-25'), 1000);
  assert.equal(fines.fineFor(loan, '2026-04-23'), 975);
});
