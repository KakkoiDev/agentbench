'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { createRouter } = require('../src/lib/router');

const noop = async () => null;

test('router matches a plain path', () => {
  const router = createRouter();
  router.get('/books', noop);
  const found = router.match('GET', '/books');
  assert.equal(found.route.pattern, '/books');
  assert.deepEqual(found.params, {});
});

test('router extracts :params', () => {
  const router = createRouter();
  router.post('/loans/:id/return', noop);
  assert.deepEqual(router.match('POST', '/loans/42/return').params, { id: '42' });
});

test('router tries routes in registration order', () => {
  const router = createRouter();
  const newForm = async () => 'new';
  router.get('/books/new', newForm);
  router.get('/books/:id', noop);
  assert.equal(router.match('GET', '/books/new').route.handler, newForm);
});

test('router reports the allowed methods of a known path', () => {
  const router = createRouter();
  router.get('/members', noop);
  router.post('/members', noop);
  router.get('/books', noop);
  assert.deepEqual(router.match('DELETE', '/members'), { allowed: ['GET', 'POST'] });
  assert.equal(router.match('GET', '/nowhere'), null);
});

test('router matches dots literally', () => {
  const router = createRouter();
  router.get('/static/:file', noop);
  router.get('/report.txt', noop);
  assert.ok(router.match('GET', '/report.txt'));
  assert.equal(router.match('GET', '/reportxtxt'), null);
  assert.deepEqual(router.match('GET', '/static/style.css').params, { file: 'style.css' });
});

test('router answers HEAD with GET routes', () => {
  const router = createRouter();
  router.get('/', noop);
  assert.ok(router.match('HEAD', '/').route);
});
