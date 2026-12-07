'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { html, raw } = require('../src/lib/template');

test('html escapes interpolated values', () => {
  const name = '<script>alert("x")</script> & co';
  assert.equal(
    String(html`<p>${name}</p>`),
    '<p>&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; co</p>',
  );
});

test('html does not escape nested html results', () => {
  const inner = html`<b>${'a<b'}</b>`;
  assert.equal(String(html`<p>${inner}</p>`), '<p><b>a&lt;b</b></p>');
});

test('html joins arrays', () => {
  const items = ['x', 'y'];
  assert.equal(String(html`<ul>${items.map((i) => html`<li>${i}</li>`)}</ul>`), '<ul><li>x</li><li>y</li></ul>');
});

test('html renders null, undefined and false as nothing but keeps 0', () => {
  assert.equal(String(html`[${null}${undefined}${false}${0}]`), '[0]');
});

test('raw opts out of escaping', () => {
  assert.equal(String(html`${raw('<hr>')}`), '<hr>');
});
