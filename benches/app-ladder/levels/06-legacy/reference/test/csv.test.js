'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { toCsv, csvField } = require('../src/lib/csv');

test('toCsv ends every line with CRLF', () => {
  assert.equal(toCsv(['a', 'b'], [[1, 2]]), 'a,b\r\n1,2\r\n');
  assert.equal(toCsv(['a'], []), 'a\r\n');
});

test('csvField quotes commas, quotes and line breaks only', () => {
  assert.equal(csvField('Dune'), 'Dune');
  assert.equal(csvField('Eats, Shoots'), '"Eats, Shoots"');
  assert.equal(csvField('The "Hobbit"'), '"The ""Hobbit"""');
  assert.equal(csvField('two\nlines'), '"two\nlines"');
  assert.equal(csvField(null), '');
});
