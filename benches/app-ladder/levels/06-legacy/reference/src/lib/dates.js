'use strict';

/**
 * Calendar dates as 'YYYY-MM-DD' strings.
 *
 * The library thinks in whole days: loans, due dates and returns are dates,
 * never timestamps. All arithmetic is done in UTC so the server's time zone
 * cannot shift a date.
 */

const { ValidationError } = require('./errors');

const DAY_MS = 24 * 60 * 60 * 1000;
const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;

function isDate(value) {
  const m = ISO_DATE.exec(value || '');
  if (!m) return false;
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  return d.getUTCFullYear() === +m[1] && d.getUTCMonth() === +m[2] - 1 && d.getUTCDate() === +m[3];
}

function toMs(value) {
  if (!isDate(value)) throw new ValidationError(`Invalid date: ${value}`);
  const [y, m, d] = value.split('-').map(Number);
  return Date.UTC(y, m - 1, d);
}

function fromMs(ms) {
  return new Date(ms).toISOString().slice(0, 10);
}

/** addDays('2026-01-30', 3) -> '2026-02-02' */
function addDays(value, days) {
  return fromMs(toMs(value) + days * DAY_MS);
}

/** Days from `from` to `to`: diffDays('2026-01-01', '2026-01-03') -> 2 (negative when `to` is earlier). */
function diffDays(from, to) {
  return Math.round((toMs(to) - toMs(from)) / DAY_MS);
}

/** The date part of a JS Date in the server's local time zone (only clock.js needs this). */
function localDate(jsDate) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${jsDate.getFullYear()}-${pad(jsDate.getMonth() + 1)}-${pad(jsDate.getDate())}`;
}

module.exports = { isDate, addDays, diffDays, localDate, DAY_MS };
