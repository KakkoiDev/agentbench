'use strict';

/**
 * Members of the library.
 *   { id, name, email, joinedOn }
 */

const COLLECTION = 'members';

function createMemberRepository(store) {
  return {
    async findAll() {
      return store.all(COLLECTION);
    },

    async findById(id) {
      return store.find(COLLECTION, id);
    },

    async findByEmail(email) {
      const members = await store.all(COLLECTION);
      return members.find((m) => m.email === email) || null;
    },

    async insert(member) {
      return store.insert(COLLECTION, member);
    },
  };
}

module.exports = { createMemberRepository };
