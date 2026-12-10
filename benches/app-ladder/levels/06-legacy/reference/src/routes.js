'use strict';

/**
 * Every route of the app, in one place. Specific paths before `:param` paths.
 */

function registerRoutes(router, c) {
  router.get('/', c.home.home);
  router.get('/static/:file', c.home.asset);

  router.get('/books', c.books.index);
  router.get('/books/new', c.books.newForm);
  router.post('/books', c.books.create);
  router.get('/books/:id', c.books.show);
  router.get('/books/:id/edit', c.books.editForm);
  router.post('/books/:id/reserve', c.books.reserve);
  router.post('/books/:id/edit', c.books.update);

  router.get('/members', c.members.index);
  router.get('/members/new', c.members.newForm);
  router.post('/members', c.members.create);
  router.get('/members/:id', c.members.show);
  router.post('/members/:id/pay', c.members.payFines);

  router.get('/loans', c.loans.index);
  router.get('/loans/overdue', c.loans.overdue);
  router.get('/loans/overdue.csv', c.loans.overdueCsv);
  router.post('/loans', c.loans.create);
  router.post('/loans/:id/return', c.loans.returnBook);
  router.post('/loans/:id/renew', c.loans.renew);
}

module.exports = { registerRoutes };
