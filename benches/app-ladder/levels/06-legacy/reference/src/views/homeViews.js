'use strict';

const { html } = require('../lib/template');
const { layout } = require('./layout');

function stat(testid, label, value, href) {
  return html`<a class="stat" href="${href}"><span data-testid="${testid}">${value}</span> ${label}</a>`;
}

function home({ counts, today }) {
  return layout({
    title: 'Home',
    active: 'home',
    body: html`
      <h1>Shelfwise</h1>
      <p class="sub">Today is ${today}.</p>
      <div class="stats">
        ${stat('stat-books', 'books', counts.books, '/books')}
        ${stat('stat-members', 'members', counts.members, '/members')}
        ${stat('stat-loans', 'books out', counts.loans, '/loans')}
        ${stat('stat-overdue', 'overdue', counts.overdue, '/loans/overdue')}
      </div>`,
  });
}

function errorPage({ status, message }) {
  return layout({
    title: status === 404 ? 'Not found' : 'Error',
    active: '',
    body: html`
      <h1>${status === 404 ? 'Not found' : 'Something is not right'}</h1>
      <p class="error" data-testid="error-message">${message}</p>
      <p><a href="javascript:history.back()">Go back</a></p>`,
  });
}

module.exports = { home, errorPage };
