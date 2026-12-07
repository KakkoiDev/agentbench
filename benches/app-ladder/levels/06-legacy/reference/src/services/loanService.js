'use strict';

/**
 * Lending: checking books out, returning and renewing them, the overdue list.
 * The rules are in README.md ("Lending rules").
 */

const { NotFoundError, ConflictError, ValidationError } = require('../lib/errors');
const dates = require('../lib/dates');
const validate = require('../lib/validate');

const LOAN_DAYS = 14;
const MAX_ACTIVE_LOANS = 5;
const MAX_RENEWALS = 1;
const BLOCKING_FINES_CENTS = 500;

function createLoanService({ bookRepository, memberRepository, loanRepository, fineService, memberService, reservationService, clock }) {
  async function loadLoan(id) {
    const loan = await loanRepository.findById(validate.id(id, 'loan'));
    if (!loan) throw new NotFoundError('No such loan.');
    return loan;
  }

  async function checkout(input) {
    const book = await bookRepository.findById(validate.id(input.bookId, 'book'));
    if (!book) throw new NotFoundError('No such book.');
    const member = await memberRepository.findById(validate.id(input.memberId, 'member'));
    if (!member) throw new NotFoundError('No such member.');
    const loanedOn = validate.optionalDate(input.loanedOn, clock.today());

    if (await loanRepository.findActiveByBook(book.id)) {
      throw new ConflictError('This book is already on loan.');
    }
    const memberLoans = await loanRepository.findByMember(member.id);
    if (memberLoans.filter((l) => !l.returnedOn).length >= MAX_ACTIVE_LOANS) {
      throw new ConflictError(`A member can borrow at most ${MAX_ACTIVE_LOANS} books at a time.`);
    }
    if (memberService.unpaidFines(memberLoans) >= BLOCKING_FINES_CENTS) {
      throw new ConflictError('This member has unpaid fines of $5.00 or more.');
    }
    await reservationService.beforeCheckout(book.id, member.id, loanedOn);

    return loanRepository.insert({
      bookId: book.id,
      memberId: member.id,
      loanedOn,
      dueOn: dates.addDays(loanedOn, LOAN_DAYS),
      returnedOn: null,
      renewals: 0,
      fineCents: 0,
      finePaid: false,
    });
  }

  async function returnBook(id, input) {
    const loan = await loadLoan(id);
    if (loan.returnedOn) throw new ConflictError('This book was already returned.');
    const returnedOn = validate.optionalDate(input.returnedOn, clock.today());
    if (dates.diffDays(loan.loanedOn, returnedOn) < 0) {
      throw new ValidationError('A book cannot be returned before it was borrowed.');
    }
    const returned = await loanRepository.update(loan.id, {
      returnedOn,
      fineCents: fineService.fineFor(loan, returnedOn),
    });
    await reservationService.bookReturned(loan.bookId, returnedOn);
    return returned;
  }

  async function renew(id) {
    const loan = await loadLoan(id);
    if (loan.returnedOn) throw new ConflictError('This book was already returned.');
    if (loan.renewals >= MAX_RENEWALS) throw new ConflictError('This loan was already renewed.');
    if (fineService.isOverdue(loan, clock.today())) {
      throw new ConflictError('An overdue loan cannot be renewed; return the book first.');
    }
    return loanRepository.update(loan.id, {
      dueOn: dates.addDays(loan.dueOn, LOAN_DAYS),
      renewals: loan.renewals + 1,
    });
  }

  /** Active loans with their book and member, oldest due date first. */
  async function listActive() {
    const today = clock.today();
    const loans = await loanRepository.findActive();
    loans.sort((a, b) => a.dueOn.localeCompare(b.dueOn) || a.id - b.id);
    const out = [];
    for (const loan of loans) {
      out.push({
        ...loan,
        book: await bookRepository.findById(loan.bookId),
        member: await memberRepository.findById(loan.memberId),
        overdue: fineService.isOverdue(loan, today),
      });
    }
    return out;
  }

  /** Loans that are overdue on `onDate`, with how late they are and the fine so far. */
  async function listOverdue(onDate) {
    const active = await listActive();
    return active
      .filter((loan) => fineService.isOverdue(loan, onDate))
      .map((loan) => ({
        ...loan,
        daysOverdue: fineService.daysOverdue(loan.dueOn, onDate),
        accruedCents: fineService.accruedFine(loan, onDate),
      }));
  }

  return { checkout, returnBook, renew, listActive, listOverdue };
}

module.exports = { createLoanService, LOAN_DAYS, MAX_ACTIVE_LOANS, BLOCKING_FINES_CENTS };
