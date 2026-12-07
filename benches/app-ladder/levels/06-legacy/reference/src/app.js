'use strict';

/**
 * Wiring: store -> repositories -> services -> controllers -> routes, and the
 * one request handler (routing, form parsing, error pages).
 */

const http = require('http');
const { URL } = require('url');

const { createRouter } = require('./lib/router');
const { createStore } = require('./lib/store');
const { createClock } = require('./lib/clock');
const { AppError } = require('./lib/errors');
const { readForm, page, send } = require('./lib/http');
const { registerRoutes } = require('./routes');

const { createBookRepository } = require('./repositories/bookRepository');
const { createMemberRepository } = require('./repositories/memberRepository');
const { createLoanRepository } = require('./repositories/loanRepository');
const { createReservationRepository } = require('./repositories/reservationRepository');

const { createFineService } = require('./services/fineService');
const { createBookService } = require('./services/bookService');
const { createMemberService } = require('./services/memberService');
const { createLoanService } = require('./services/loanService');
const { createReservationService } = require('./services/reservationService');

const { createBookController } = require('./controllers/bookController');
const { createMemberController } = require('./controllers/memberController');
const { createLoanController } = require('./controllers/loanController');
const { createHomeController } = require('./controllers/homeController');

const { errorPage } = require('./views/homeViews');

/** Builds the services on a store (tests use this without HTTP). */
function createServices({ store, clock }) {
  const repos = {
    bookRepository: createBookRepository(store),
    memberRepository: createMemberRepository(store),
    loanRepository: createLoanRepository(store),
    reservationRepository: createReservationRepository(store),
  };
  const fineService = createFineService();
  const memberService = createMemberService({ ...repos, fineService, clock });
  const reservationService = createReservationService({ ...repos, clock });
  const bookService = createBookService({ ...repos, reservationService, clock });
  const loanService = createLoanService({ ...repos, fineService, memberService, reservationService, clock });
  return { ...repos, fineService, memberService, bookService, loanService, reservationService, clock };
}

function createApp({ dataDir, clock = createClock() }) {
  const store = createStore(dataDir);
  const services = createServices({ store, clock });
  const controllers = {
    home: createHomeController(services),
    books: createBookController(services),
    members: createMemberController(services),
    loans: createLoanController(services),
  };
  const router = createRouter();
  registerRoutes(router, controllers);

  async function handle(req, res) {
    const url = new URL(req.url, 'http://localhost');
    let result;
    try {
      const found = router.match(req.method, url.pathname);
      if (!found) {
        result = page(errorPage({ status: 404, message: 'Page not found.' }), 404);
      } else if (found.allowed) {
        result = page(errorPage({ status: 405, message: 'Method not allowed.' }), 405);
        result.headers.Allow = found.allowed.join(', ');
      } else {
        const ctx = {
          req,
          method: req.method,
          path: url.pathname,
          params: found.params,
          query: Object.fromEntries(url.searchParams),
          form: req.method === 'POST' ? await readForm(req) : {},
        };
        result = await found.route.handler(ctx);
      }
    } catch (err) {
      if (err instanceof AppError) {
        result = page(errorPage({ status: err.status, message: err.message }), err.status);
      } else {
        console.error(`${req.method} ${req.url}:`, err);
        result = page(errorPage({ status: 500, message: 'Something went wrong.' }), 500);
      }
    }
    send(res, result, req.method);
  }

  const server = http.createServer((req, res) => {
    handle(req, res).catch((err) => {
      console.error('response failed:', err);
      res.destroy();
    });
  });

  return { server, services, router };
}

module.exports = { createApp, createServices };
