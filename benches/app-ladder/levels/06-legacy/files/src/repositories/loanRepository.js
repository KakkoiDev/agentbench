'use strict';

/**
 * Loans: a book lent to a member.
 *   { id, bookId, memberId, loanedOn, dueOn, returnedOn, renewals, fineCents, finePaid }
 * `returnedOn` is null while the book is out. `fineCents` is set when the
 * book comes back (0 when it was on time).
 */

const COLLECTION = 'loans';

function createLoanRepository(store) {
  return {
    async findAll() {
      return store.all(COLLECTION);
    },

    async findById(id) {
      return store.find(COLLECTION, id);
    },

    async findActive() {
      const loans = await store.all(COLLECTION);
      return loans.filter((l) => !l.returnedOn);
    },

    async findActiveByBook(bookId) {
      const loans = await store.all(COLLECTION);
      return loans.find((l) => l.bookId === bookId && !l.returnedOn) || null;
    },

    async findByBook(bookId) {
      const loans = await store.all(COLLECTION);
      return loans.filter((l) => l.bookId === bookId);
    },

    async findByMember(memberId) {
      const loans = await store.all(COLLECTION);
      return loans.filter((l) => l.memberId === memberId);
    },

    async insert(loan) {
      return store.insert(COLLECTION, loan);
    },

    async update(id, changes) {
      return store.update(COLLECTION, id, changes);
    },
  };
}

module.exports = { createLoanRepository };
