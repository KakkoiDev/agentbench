'use strict';

const { html } = require('../lib/template');
const { formatCents } = require('../lib/money');
const { layout } = require('./layout');
const { bookStatusText, emptyRow, field } = require('./shared');

function bookRow(book) {
  return html`<tr data-testid="book-row" data-book-id="${book.id}">
    <td data-testid="book-title"><a href="/books/${book.id}">${book.title}</a></td>
    <td data-testid="book-author">${book.author}</td>
    <td>${book.year || ''}</td>
    <td data-testid="book-status">${book.status.code === 'on_loan' ? `On loan, due ${book.status.loan.dueOn}` : 'Available'}</td>
  </tr>`;
}

function bookList({ books }) {
  return layout({
    title: 'Books',
    active: 'books',
    body: html`
      <div class="heading">
        <h1>Books</h1>
        <a class="button" href="/books/new">Add a book</a>
      </div>
      <table data-testid="book-list">
        <thead><tr><th>Title</th><th>Author</th><th>Year</th><th>Status</th></tr></thead>
        <tbody>
          ${books.length ? books.map(bookRow) : emptyRow(4, 'No books yet.')}
        </tbody>
      </table>`,
  });
}

function historyRow(loan) {
  return html`<tr data-testid="history-row">
    <td><a href="/members/${loan.memberId}">${loan.member ? loan.member.name : '(gone)'}</a></td>
    <td>${loan.loanedOn}</td>
    <td>${loan.dueOn}</td>
    <td>${loan.returnedOn || 'out'}</td>
    <td>${loan.returnedOn ? formatCents(loan.fineCents) : ''}</td>
  </tr>`;
}

function checkoutForm(book, members, today) {
  if (book.status.code !== 'available') return '';
  return html`<form method="post" action="/loans" class="card" data-testid="checkout-form">
    <h2>Lend this book</h2>
    <input type="hidden" name="book_id" value="${book.id}">
    <label>Member
      <select name="member_id" required>
        ${members.map((m) => html`<option value="${m.id}">${m.name} (${m.email})</option>`)}
      </select>
    </label>
    ${field({ label: 'Loan date', name: 'loaned_on', type: 'date', value: today })}
    <button type="submit">Lend</button>
  </form>`;
}

function bookPage({ book, members, today }) {
  return layout({
    title: book.title,
    active: 'books',
    body: html`
      <h1 data-testid="book-title">${book.title}</h1>
      <p class="sub"><span data-testid="book-author">${book.author}</span>${book.year ? html` · ${book.year}` : ''}${book.isbn ? html` · ISBN ${book.isbn}` : ''}</p>
      <p class="status" data-testid="book-status">${bookStatusText(book.status)}</p>
      <p><a href="/books/${book.id}/edit">Edit</a></p>
      ${checkoutForm(book, members, today)}
      <h2>History</h2>
      <table>
        <thead><tr><th>Member</th><th>Loaned</th><th>Due</th><th>Returned</th><th>Fine</th></tr></thead>
        <tbody>${book.history.length ? book.history.map(historyRow) : emptyRow(5, 'Never lent.')}</tbody>
      </table>`,
  });
}

function bookForm({ book, action, heading }) {
  const b = book || {};
  return layout({
    title: heading,
    active: 'books',
    body: html`
      <h1>${heading}</h1>
      <form method="post" action="${action}" class="card" data-testid="book-form">
        ${field({ label: 'Title', name: 'title', value: b.title || '', required: true })}
        ${field({ label: 'Author', name: 'author', value: b.author || '', required: true })}
        ${book ? '' : field({ label: 'ISBN', name: 'isbn' })}
        ${field({ label: 'Year', name: 'year', value: b.year || '' })}
        <button type="submit">Save</button>
      </form>`,
  });
}

module.exports = { bookList, bookPage, bookForm };
