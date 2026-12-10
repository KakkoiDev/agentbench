'use strict';

/**
 * Reservations (see "Reservations" in README.md): a member can reserve a book
 * that is out; when it comes back it is held for them for HOLD_DAYS days.
 */

const { NotFoundError, ConflictError, ValidationError } = require('../lib/errors');
const dates = require('../lib/dates');
const validate = require('../lib/validate');

const HOLD_DAYS = 3;

function createReservationService({ reservationRepository, bookRepository, memberRepository, loanRepository, clock }) {
  /** The book's reservation that still counts on `onDate` (an expired hold does not). */
  async function currentFor(bookId, onDate) {
    const reservation = await reservationRepository.findOpenByBook(bookId);
    if (!reservation) return null;
    if (reservation.holdUntil && dates.diffDays(reservation.holdUntil, onDate) > 0) return null;
    return reservation;
  }

  async function reserve(input) {
    const book = await bookRepository.findById(validate.id(input.bookId, 'book'));
    if (!book) throw new NotFoundError('No such book.');
    const member = await memberRepository.findById(validate.id(input.memberId, 'member'));
    if (!member) throw new NotFoundError('No such member.');
    const today = clock.today();

    if (await currentFor(book.id, today)) throw new ConflictError('This book is already reserved.');
    const loan = await loanRepository.findActiveByBook(book.id);
    if (!loan) throw new ValidationError('This book is available; borrow it instead.');
    if (loan.memberId === member.id) throw new ValidationError('This member already has this book on loan.');

    const stale = await reservationRepository.findOpenByBook(book.id);
    if (stale) await reservationRepository.update(stale.id, { endedOn: today, endReason: 'expired' });
    return reservationRepository.insert({
      bookId: book.id,
      memberId: member.id,
      reservedOn: today,
      holdUntil: null,
      endedOn: null,
      endReason: null,
    });
  }

  /** The book came back on `returnedOn`: start the hold of its reservation, if any. */
  async function bookReturned(bookId, returnedOn) {
    const reservation = await reservationRepository.findOpenByBook(bookId);
    if (!reservation || reservation.holdUntil) return null;
    return reservationRepository.update(reservation.id, { holdUntil: dates.addDays(returnedOn, HOLD_DAYS) });
  }

  /**
   * A member is about to borrow the book on `loanedOn`. Throws when the book is
   * held for someone else; closes the reservation it fulfils or that expired.
   */
  async function beforeCheckout(bookId, memberId, loanedOn) {
    const reservation = await reservationRepository.findOpenByBook(bookId);
    if (!reservation || !reservation.holdUntil) return;
    const held = dates.diffDays(reservation.holdUntil, loanedOn) <= 0;
    if (held && reservation.memberId !== memberId) {
      throw new ConflictError('This book is on hold for another member.');
    }
    await reservationRepository.update(reservation.id, {
      endedOn: loanedOn,
      endReason: held ? 'borrowed' : 'expired',
    });
  }

  /** The reservation to show on the book's page today, with its member. */
  async function forBookPage(bookId) {
    const reservation = await currentFor(bookId, clock.today());
    if (!reservation) return null;
    return { ...reservation, member: await memberRepository.findById(reservation.memberId) };
  }

  return { reserve, bookReturned, beforeCheckout, forBookPage, currentFor };
}

module.exports = { createReservationService, HOLD_DAYS };
