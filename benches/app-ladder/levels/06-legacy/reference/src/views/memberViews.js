'use strict';

const { html } = require('../lib/template');
const { formatCents } = require('../lib/money');
const { layout } = require('./layout');
const { emptyRow, field } = require('./shared');

function memberRow(member) {
  return html`<tr data-testid="member-row" data-member-id="${member.id}">
    <td data-testid="member-name"><a href="/members/${member.id}">${member.name}</a></td>
    <td>${member.email}</td>
    <td>${member.activeLoans}</td>
    <td data-testid="member-fines">${formatCents(member.unpaidCents)}</td>
  </tr>`;
}

function memberList({ members }) {
  return layout({
    title: 'Members',
    active: 'members',
    body: html`
      <div class="heading">
        <h1>Members</h1>
        <a class="button" href="/members/new">Add a member</a>
      </div>
      <table data-testid="member-list">
        <thead><tr><th>Name</th><th>Email</th><th>Books out</th><th>Unpaid fines</th></tr></thead>
        <tbody>${members.length ? members.map(memberRow) : emptyRow(4, 'No members yet.')}</tbody>
      </table>`,
  });
}

function activeLoanRow(loan, today) {
  return html`<tr data-testid="loan-row" data-loan-id="${loan.id}" class="${loan.overdue ? 'overdue' : ''}">
    <td data-testid="loan-book"><a href="/books/${loan.bookId}">${loan.book ? loan.book.title : '(gone)'}</a></td>
    <td>${loan.loanedOn}</td>
    <td data-testid="loan-due">${loan.dueOn}${loan.overdue ? html` <span class="tag">overdue</span>` : ''}</td>
    <td data-testid="loan-fine">${formatCents(loan.accruedCents)}</td>
    <td class="actions">
      <form method="post" action="/loans/${loan.id}/return" class="inline">
        <input type="date" name="returned_on" value="${today}">
        <button type="submit">Return</button>
      </form>
      <form method="post" action="/loans/${loan.id}/renew" class="inline">
        <button type="submit">Renew</button>
      </form>
    </td>
  </tr>`;
}

function pastLoanRow(loan) {
  return html`<tr data-testid="past-loan-row" data-loan-id="${loan.id}">
    <td><a href="/books/${loan.bookId}">${loan.book ? loan.book.title : '(gone)'}</a></td>
    <td>${loan.loanedOn}</td>
    <td>${loan.dueOn}</td>
    <td>${loan.returnedOn}</td>
    <td data-testid="loan-fine">${formatCents(loan.fineCents)}${loan.fineCents && loan.finePaid ? ' (paid)' : ''}</td>
  </tr>`;
}

function memberPage({ member, today }) {
  return layout({
    title: member.name,
    active: 'members',
    body: html`
      <h1 data-testid="member-name">${member.name}</h1>
      <p class="sub"><span data-testid="member-email">${member.email}</span> · member since ${member.joinedOn}</p>
      <div class="card">
        <p>Unpaid fines: <strong data-testid="member-fines">${formatCents(member.unpaidCents)}</strong></p>
        ${member.unpaidCents > 0
          ? html`<form method="post" action="/members/${member.id}/pay"><button type="submit">Mark fines as paid</button></form>`
          : ''}
      </div>
      <h2>Books out</h2>
      <table data-testid="active-loans">
        <thead><tr><th>Book</th><th>Loaned</th><th>Due</th><th>Fine so far</th><th></th></tr></thead>
        <tbody>${member.activeLoans.length ? member.activeLoans.map((l) => activeLoanRow(l, today)) : emptyRow(5, 'Nothing out.')}</tbody>
      </table>
      <h2>Returned</h2>
      <table data-testid="past-loans">
        <thead><tr><th>Book</th><th>Loaned</th><th>Due</th><th>Returned</th><th>Fine</th></tr></thead>
        <tbody>${member.pastLoans.length ? member.pastLoans.map(pastLoanRow) : emptyRow(5, 'Nothing returned yet.')}</tbody>
      </table>`,
  });
}

function memberForm() {
  return layout({
    title: 'New member',
    active: 'members',
    body: html`
      <h1>New member</h1>
      <form method="post" action="/members" class="card" data-testid="member-form">
        ${field({ label: 'Name', name: 'name', required: true })}
        ${field({ label: 'Email', name: 'email', type: 'email', required: true })}
        <button type="submit">Save</button>
      </form>`,
  });
}

module.exports = { memberList, memberPage, memberForm };
