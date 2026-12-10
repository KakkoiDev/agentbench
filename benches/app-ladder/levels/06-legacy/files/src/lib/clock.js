'use strict';

/**
 * Today's date for the whole app.
 *
 * Services ask the clock instead of calling `new Date()`, so tests and demos
 * can fix the date: LIBRARY_TODAY=2026-03-20 sh start.sh
 */

const { isDate, localDate } = require('./dates');

function createClock(env) {
  const source = env || process.env;
  return {
    today() {
      const fixed = source.LIBRARY_TODAY;
      if (fixed && isDate(fixed)) return fixed;
      return localDate(new Date());
    },
  };
}

/** A clock stuck on one date (for tests). */
function fixedClock(date) {
  return { today: () => date };
}

module.exports = { createClock, fixedClock };
