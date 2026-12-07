'use strict';

/**
 * Test helpers: a fresh store in a temp folder, a fixed clock, a running app.
 */

const fs = require('fs');
const os = require('os');
const path = require('path');
const { createStore } = require('../src/lib/store');
const { fixedClock } = require('../src/lib/clock');
const { createApp, createServices } = require('../src/app');

function tempDir() {
  return fs.mkdtempSync(path.join(os.tmpdir(), 'shelfwise-test-'));
}

/** All services on an empty store, with today fixed to `today`. */
function makeServices(today = '2026-03-01') {
  return createServices({ store: createStore(tempDir()), clock: fixedClock(today) });
}

/** Adds a member and a book; returns both. */
async function aMemberAndABook(services, { email = 'rosa@example.org', title = 'Dune' } = {}) {
  const member = await services.memberService.addMember({ name: 'Rosa Diaz', email });
  const book = await services.bookService.addBook({ title, author: 'Frank Herbert' });
  return { member, book };
}

/** Starts the whole app on a free port; `await app.close()` when done. */
async function startApp(today = '2026-03-01') {
  const { server } = createApp({ dataDir: tempDir(), clock: fixedClock(today) });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const base = `http://127.0.0.1:${server.address().port}`;
  return {
    base,
    /** fetch() relative to the app, without following redirects. */
    request(pathname, options = {}) {
      return fetch(base + pathname, { redirect: 'manual', ...options });
    },
    /** POSTs a form (an object) without following redirects. */
    post(pathname, form) {
      return fetch(base + pathname, {
        method: 'POST',
        redirect: 'manual',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: new URLSearchParams(form).toString(),
      });
    },
    close: () => new Promise((resolve) => server.close(resolve)),
  };
}

module.exports = { tempDir, makeServices, aMemberAndABook, startApp };
