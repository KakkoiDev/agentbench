'use strict';

const { html } = require('../lib/template');
const { formatCents } = require('../lib/money');
const { layout } = require('./layout');
const { days, emptyRow } = require('./shared');

function loanRow(loan) {
  return html`<tr data-testid="loan-row" data-loan-id="${loan.id}" class="${loan.overdue ? 'overdue' : ''}">
    <td><a href="/books/${loan.bookId}">${loan.book.title}</a></td>
    <td><a href="/members/${loan.memberId}">${loan.member.name}</a></td>
    <td>${loan.loanedOn}</td>
    <td data-testid="loan-due">${loan.dueOn}${loan.overdue ? html` <span class="tag">overdue</span>` : ''}</td>
  </tr>`;
}

function loanList({ loans }) {
  return layout({
    title: 'Loans',
    active: 'loans',
    body: html`
      <h1>Books out</h1>
      <table data-testid="loan-list">
        <thead><tr><th>Book</th><th>Member</th><th>Loaned</th><th>Due</th></tr></thead>
        <tbody>${loans.length ? loans.map(loanRow) : emptyRow(4, 'No books are out.')}</tbody>
      </table>`,
  });
}

function overdueRow(loan) {
  return html`<tr data-testid="overdue-row" data-loan-id="${loan.id}">
    <td><a href="/books/${loan.bookId}">${loan.book.title}</a></td>
    <td><a href="/members/${loan.memberId}">${loan.member.name}</a></td>
    <td>${loan.member.email}</td>
    <td>${loan.dueOn}</td>
    <td data-testid="overdue-days">${days(loan.daysOverdue)}</td>
    <td data-testid="overdue-fine">${formatCents(loan.accruedCents)}</td>
  </tr>`;
}

function overdueList({ loans, today }) {
  return layout({
    title: 'Overdue',
    active: 'overdue',
    body: html`
      <div class="heading">
        <h1>Overdue on ${today}</h1>
        <a class="button" href="/loans/overdue.csv">Download CSV</a>
      </div>
      <table data-testid="overdue-list">
        <thead><tr><th>Book</th><th>Member</th><th>Email</th><th>Due</th><th>Late</th><th>Fine so far</th></tr></thead>
        <tbody>${loans.length ? loans.map(overdueRow) : emptyRow(6, 'Nothing is overdue.')}</tbody>
      </table>`,
  });
}

module.exports = { loanList, overdueList };
