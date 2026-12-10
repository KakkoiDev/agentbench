'use strict';

/**
 * Reservations: a member waiting for a book that is out.
 *   { id, bookId, memberId, reservedOn, holdUntil, endedOn, endReason }
 * `holdUntil` is set when the book comes back (the last day it is kept for
 * the member). `endedOn`/`endReason` ('borrowed' or 'expired') close it.
 */

const COLLECTION = 'reservations';

function createReservationRepository(store) {
  return {
    async findOpenByBook(bookId) {
      const reservations = await store.all(COLLECTION);
      return reservations.find((r) => r.bookId === bookId && !r.endedOn) || null;
    },

    async insert(reservation) {
      return store.insert(COLLECTION, reservation);
    },

    async update(id, changes) {
      return store.update(COLLECTION, id, changes);
    },
  };
}

module.exports = { createReservationRepository };
