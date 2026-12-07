'use strict';

const fs = require('fs');
const path = require('path');
const { page, text } = require('../lib/http');
const { NotFoundError } = require('../lib/errors');
const views = require('../views/homeViews');

const PUBLIC_DIR = path.join(__dirname, '..', '..', 'public');
const TYPES = { '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.svg': 'image/svg+xml' };

function createHomeController({ bookService, memberService, loanService, clock }) {
  return {
    async home() {
      const today = clock.today();
      const [books, members, loans, overdue] = await Promise.all([
        bookService.listBooks(),
        memberService.listMembers(),
        loanService.listActive(),
        loanService.listOverdue(today),
      ]);
      const counts = { books: books.length, members: members.length, loans: loans.length, overdue: overdue.length };
      return page(views.home({ counts, today }));
    },

    async asset(ctx) {
      const name = path.basename(ctx.params.file);
      const type = TYPES[path.extname(name)];
      if (!type) throw new NotFoundError();
      try {
        return text(await fs.promises.readFile(path.join(PUBLIC_DIR, name), 'utf8'), type);
      } catch (err) {
        if (err.code === 'ENOENT') throw new NotFoundError();
        throw err;
      }
    },
  };
}

module.exports = { createHomeController };
