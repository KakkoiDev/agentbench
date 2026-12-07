'use strict';

const { html } = require('../lib/template');
const { formatCents } = require('../lib/money');
const { layout } = require('./layout');
const { bookStatusText, emptyRow, field } = require('./shared');

function shortStatus(status) {
  if (status.code === 'on_loan') return `On loan, due ${status.loan.dueOn}`;
  if (status.code === 'on_hold') return `On hold until ${status.holdUntil}`;
  return 'Available';
}

function bookRow(book) {
  return html`<tr data-testid="book-row" data-book-id="${book.id}">
    <td data-testid="book-title"><a href="/books/${book.id}">${book.title}</a></td>
    <td data-testid="book-author">${book.author}</td>
    <td>${book.year || ''}</td>
    <td data-testid="book-status">${shortStatus(book.status)}</td>
  </tr>`;
}

function pageHref(q, n) {
  const params = new URLSearchParams();
  if (q) params.set('q', q);
  params.set('page', String(n));
  return `/books?${params}`;
}

function emptyMessage(q) {
  if (!q) return emptyRow(4, 'No books yet.');
  return html`<tr class="empty"><td colspan="4" data-testid="no-results">No books match "${q}".</td></tr>`;
}

function bookList({ books, q, page, pages, total }) {
  return layout({
    title: 'Books',
    active: 'books',
    body: html`
      <div class="heading">
        <h1>Books</h1>
        <a class="button" href="/books/new">Add a book</a>
      </div>
      <form method="get" action="/books" class="search" data-testid="search-form">
        <input type="search" name="q" value="${q}" placeholder="Title or author" data-testid="search-input">
        <button type="submit">Search</button>
      </form>
      <p class="sub" data-testid="result-count">${total === 1 ? '1 book' : `${total} books`}</p>
      <table data-testid="book-list">
        <thead><tr><th>Title</th><th>Author</th><th>Year</th><th>Status</th></tr></thead>
        <tbody>
          ${books.length ? books.map(bookRow) : emptyMessage(q)}
        </tbody>
      </table>
      <nav class="pager">
        ${page > 1 ? html`<a href="${pageHref(q, page - 1)}" data-testid="prev-page">Previous</a>` : ''}
        <span data-testid="page-info">Page ${page} of ${pages}</span>
        ${page < pages ? html`<a href="${pageHref(q, page + 1)}" data-testid="next-page">Next</a>` : ''}
      </nav>`,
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
  if (book.status.code === 'on_loan') return '';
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

function reservationBlock(book, members) {
  if (book.reservation) {
    return html`<p data-testid="reservation">Reserved by ${book.reservation.member.name} on ${book.reservation.reservedOn}</p>`;
  }
  if (book.status.code !== 'on_loan') return '';
  return html`<form method="post" action="/books/${book.id}/reserve" class="card" data-testid="reserve-form">
    <h2>Reserve this book</h2>
    <label>Member
      <select name="member_id" required>
        ${members.map((m) => html`<option value="${m.id}">${m.name} (${m.email})</option>`)}
      </select>
    </label>
    <button type="submit">Reserve</button>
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
      ${reservationBlock(book, members)}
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
