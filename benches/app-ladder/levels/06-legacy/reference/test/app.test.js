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

test('the books page searches and links to the next page', async (t) => {
  const app = await startApp();
  t.after(app.close);
  for (let i = 1; i <= 11; i++) await app.post('/books', { title: `Saga ${i}`, author: 'Anon' });
  const page = await (await app.request('/books?q=saga')).text();
  assert.match(page, /data-testid="page-info">Page 1 of 2</);
  assert.match(page, /data-testid="next-page"/);
  assert.match(await (await app.request('/books?q=zzz')).text(), /data-testid="no-results">No books match "zzz".</);
});

test('the overdue CSV lists overdue loans', async (t) => {
  const app = await startApp('2026-03-20');
  t.after(app.close);
  await app.post('/books', { title: 'Eats, Shoots & Leaves', author: 'Lynne Truss' });
  await app.post('/members', { name: 'Rosa Diaz', email: 'rosa@example.org' });
  await app.post('/loans', { book_id: '1', member_id: '1', loaned_on: '2026-03-01' });
  const res = await app.request('/loans/overdue.csv');
  assert.equal(res.status, 200);
  assert.equal(res.headers.get('content-type'), 'text/csv; charset=utf-8');
  assert.equal(res.headers.get('content-disposition'), 'attachment; filename="overdue-2026-03-20.csv"');
  assert.equal(
    await res.text(),
    'loan_id,book_title,isbn,member_name,member_email,loaned_on,due_on\r\n' +
      '1,"Eats, Shoots & Leaves",,Rosa Diaz,rosa@example.org,2026-03-01,2026-03-15\r\n',
  );
  assert.equal((await app.request('/loans/overdue.csv?on=someday')).status, 400);
});

test('a member reserves a book from its page', async (t) => {
  const app = await startApp('2026-03-05');
  t.after(app.close);
  await app.post('/books', { title: 'Dune', author: 'Frank Herbert' });
  await app.post('/members', { name: 'Rosa Diaz', email: 'rosa@example.org' });
  await app.post('/members', { name: 'Tom Okafor', email: 'tom@example.org' });
  assert.equal((await app.post('/books/1/reserve', { member_id: '2' })).status, 400);
  await app.post('/loans', { book_id: '1', member_id: '1', loaned_on: '2026-03-01' });
  const res = await app.post('/books/1/reserve', { member_id: '2' });
  assert.equal(res.status, 303);
  assert.match(await (await app.request('/books/1')).text(), /data-testid="reservation">Reserved by Tom Okafor on 2026-03-05</);
});
