'use strict';

/**
 * Money is always an integer number of cents (`fineCents`, `balanceCents`).
 * Format it only in views.
 */

function formatCents(cents) {
  const sign = cents < 0 ? '-' : '';
  const abs = Math.abs(cents);
  const dollars = Math.floor(abs / 100);
  const rest = String(abs % 100).padStart(2, '0');
  return `${sign}$${dollars}.${rest}`;
}

module.exports = { formatCents };
