'use strict';

/**
 * Late fines (see "Lending rules" in README.md).
 */

const dates = require('../lib/dates');

const FINE_PER_DAY_CENTS = 25;
const MAX_FINE_CENTS = 1000;

function createFineService() {
  /** How many days late a loan due on `dueOn` is on `onDate` (0 when not late). */
  function daysOverdue(dueOn, onDate) {
    const days = dates.diffDays(dueOn, onDate);
    // a loan is late from its due date on: count that day too
    return days >= 0 ? days + 1 : 0;
  }

  function isOverdue(loan, onDate) {
    return !loan.returnedOn && daysOverdue(loan.dueOn, onDate) > 0;
  }

  /** The fine for a loan returned on `returnedOn`. */
  function fineFor(loan, returnedOn) {
    const days = daysOverdue(loan.dueOn, returnedOn);
    return Math.min(days * FINE_PER_DAY_CENTS, MAX_FINE_CENTS);
  }

  /** The fine the member would pay if the book came back on `onDate`. */
  function accruedFine(loan, onDate) {
    if (loan.returnedOn) return loan.fineCents || 0;
    return fineFor(loan, onDate);
  }

  return { daysOverdue, isOverdue, fineFor, accruedFine };
}

module.exports = { createFineService, FINE_PER_DAY_CENTS, MAX_FINE_CENTS };
