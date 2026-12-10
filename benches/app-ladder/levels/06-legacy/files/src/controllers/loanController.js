'use strict';

const { page, redirect } = require('../lib/http');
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
  };
}

module.exports = { createLoanController };
