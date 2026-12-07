'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { formatCents } = require('../src/lib/money');

test('formatCents formats dollars and cents', () => {
  assert.equal(formatCents(0), '$0.00');
  assert.equal(formatCents(25), '$0.25');
  assert.equal(formatCents(1000), '$10.00');
  assert.equal(formatCents(123456), '$1234.56');
  assert.equal(formatCents(-75), '-$0.75');
});
