'use strict';

/** Small view pieces used by several pages. */

const { html } = require('../lib/template');

function bookStatusText(status) {
  if (status.code === 'on_loan') {
    const who = status.member ? ` to ${status.member.name}` : '';
    return `On loan${who}, due ${status.loan.dueOn}`;
  }
  if (status.code === 'on_hold') {
    return `On hold for ${status.member ? status.member.name : 'a member'} until ${status.holdUntil}`;
  }
  return 'Available';
}

function days(n) {
  return n === 1 ? '1 day' : `${n} days`;
}

function emptyRow(colspan, message) {
  return html`<tr class="empty"><td colspan="${colspan}">${message}</td></tr>`;
}

function field({ label, name, type = 'text', value = '', required = false }) {
  return html`<label>${label}
    <input type="${type}" name="${name}" value="${value}" ${required ? html`required` : ''}>
  </label>`;
}

module.exports = { bookStatusText, days, emptyRow, field };
