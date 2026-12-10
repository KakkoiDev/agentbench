'use strict';

const { page, redirect, text } = require('../lib/http');
const validate = require('../lib/validate');
const { toCsv } = require('../lib/csv');
const views = require('../views/loanViews');

function createLoanController({ loanService, clock }) {
  return {
    async index() {
      const loans = await loanService.listActive();
      return page(views.loanList({ loans }));
    },

    async create(ctx) {
      const loan = await loanService.checkout({
        bookId: ctx.form.book_id,
        memberId: ctx.form.member_id,
        loanedOn: ctx.form.loaned_on,
      });
      return redirect(`/members/${loan.memberId}`);
    },

    async returnBook(ctx) {
      const loan = await loanService.returnBook(ctx.params.id, { returnedOn: ctx.form.returned_on });
      return redirect(`/members/${loan.memberId}`);
    },

    async renew(ctx) {
      const loan = await loanService.renew(ctx.params.id);
      return redirect(`/members/${loan.memberId}`);
    },

    async overdue() {
      const today = clock.today();
      const loans = await loanService.listOverdue(today);
      return page(views.overdueList({ loans, today }));
    },

    async overdueCsv(ctx) {
      const on = validate.optionalDate(ctx.query.on, clock.today());
      const loans = await loanService.listOverdue(on);
      const body = toCsv(
        ['loan_id', 'book_title', 'isbn', 'member_name', 'member_email', 'loaned_on', 'due_on'],
        loans.map((l) => [l.id, l.book.title, l.book.isbn, l.member.name, l.member.email, l.loanedOn, l.dueOn]),
      );
      return text(body, 'text/csv; charset=utf-8', 200, {
        'Content-Disposition': `attachment; filename="overdue-${on}.csv"`,
      });
    },
  };
}

module.exports = { createLoanController };
