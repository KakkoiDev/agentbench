'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const dates = require('../src/lib/dates');
const { createClock } = require('../src/lib/clock');
const { ValidationError } = require('../src/lib/errors');

test('isDate accepts real calendar dates only', () => {
  assert.equal(dates.isDate('2026-02-28'), true);
  assert.equal(dates.isDate('2028-02-29'), true);
  assert.equal(dates.isDate('2026-02-29'), false);
  assert.equal(dates.isDate('2026-2-1'), false);
  assert.equal(dates.isDate(''), false);
});

test('addDays crosses months and years', () => {
  assert.equal(dates.addDays('2026-01-30', 3), '2026-02-02');
  assert.equal(dates.addDays('2026-12-25', 14), '2027-01-08');
  assert.equal(dates.addDays('2026-03-01', -1), '2026-02-28');
});

test('diffDays counts whole days, negative backwards', () => {
  assert.equal(dates.diffDays('2026-03-01', '2026-03-15'), 14);
  assert.equal(dates.diffDays('2026-03-15', '2026-03-01'), -14);
  assert.equal(dates.diffDays('2026-03-29', '2026-03-30'), 1);
});

test('diffDays rejects bad dates with a ValidationError', () => {
  assert.throws(() => dates.diffDays('2026-03-01', 'soon'), ValidationError);
});

test('the clock honours LIBRARY_TODAY', () => {
  assert.equal(createClock({ LIBRARY_TODAY: '2026-03-20' }).today(), '2026-03-20');
  assert.match(createClock({}).today(), /^\d{4}-\d{2}-\d{2}$/);
});
