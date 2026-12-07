'use strict';

const { page, redirect } = require('../lib/http');
const views = require('../views/bookViews');

function createBookController({ bookService, memberService, reservationService, clock }) {
  return {
    async index(ctx) {
      const result = await bookService.searchBooks({ q: ctx.query.q, page: ctx.query.page });
      return page(views.bookList(result));
    },

    async newForm() {
      return page(views.bookForm({ action: '/books', heading: 'Add a book' }));
    },

    async create(ctx) {
      const book = await bookService.addBook({
        title: ctx.form.title,
        author: ctx.form.author,
        isbn: ctx.form.isbn,
        year: ctx.form.year,
      });
      return redirect(`/books/${book.id}`);
    },

    async show(ctx) {
      const book = await bookService.getBook(ctx.params.id);
      const members = await memberService.listMembers();
      return page(views.bookPage({ book, members, today: clock.today() }));
    },

    async reserve(ctx) {
      const reservation = await reservationService.reserve({ bookId: ctx.params.id, memberId: ctx.form.member_id });
      return redirect(`/books/${reservation.bookId}`);
    },

    async editForm(ctx) {
      const book = await bookService.getBook(ctx.params.id);
      return page(views.bookForm({ book, action: `/books/${book.id}/edit`, heading: `Edit ${book.title}` }));
    },

    async update(ctx) {
      const book = await bookService.updateBook(ctx.params.id, {
        title: ctx.form.title,
        author: ctx.form.author,
        year: ctx.form.year,
      });
      return redirect(`/books/${book.id}`);
    },
  };
}

module.exports = { createBookController };
