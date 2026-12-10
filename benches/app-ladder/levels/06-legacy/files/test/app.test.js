'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { startApp } = require('./helpers');

test('the home page shows the counts', async (t) => {
  const app = await startApp();
  t.after(app.close);
  const res = await app.request('/');
  assert.equal(res.status, 200);
  assert.match(await res.text(), /data-testid="stat-books">0</);
});

test('adding a book redirects to its page', async (t) => {
  const app = await startApp();
  t.after(app.close);
  const res = await app.post('/books', { title: 'Dune', author: 'Frank Herbert' });
  assert.equal(res.status, 303);
  assert.equal(res.headers.get('location'), '/books/1');
  const page = await (await app.request('/books/1')).text();
  assert.match(page, /data-testid="book-status">Available</);
});

test('a validation error is a 400 page with the message', async (t) => {
  const app = await startApp();
  t.after(app.close);
  const res = await app.post('/members', { name: '', email: 'x@example.org' });
  assert.equal(res.status, 400);
  assert.match(await res.text(), /data-testid="error-message">Name is required.</);
});

test('unknown pages are 404 and wrong methods 405', async (t) => {
  const app = await startApp();
  t.after(app.close);
  assert.equal((await app.request('/nope')).status, 404);
  assert.equal((await app.request('/books/77')).status, 404);
  const res = await app.request('/loans/1/return');
  assert.equal(res.status, 405);
  assert.equal(res.headers.get('allow'), 'POST');
});

test('the stylesheet is served', async (t) => {
  const app = await startApp();
  t.after(app.close);
  const res = await app.request('/static/style.css');
  assert.equal(res.status, 200);
  assert.match(res.headers.get('content-type'), /^text\/css/);
});
