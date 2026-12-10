'use strict';

/**
 * Books: one record per physical copy.
 *   { id, title, author, isbn, year, addedOn }
 */

const COLLECTION = 'books';

function createBookRepository(store) {
  return {
    async findAll() {
      return store.all(COLLECTION);
    },

    async findById(id) {
      return store.find(COLLECTION, id);
    },

    async findByIsbn(isbn) {
      const books = await store.all(COLLECTION);
      return books.find((b) => b.isbn && b.isbn === isbn) || null;
    },

    async insert(book) {
      return store.insert(COLLECTION, book);
    },

    async update(id, changes) {
      return store.update(COLLECTION, id, changes);
    },
  };
}

module.exports = { createBookRepository };
