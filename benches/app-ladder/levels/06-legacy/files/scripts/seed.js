'use strict';

/**
 * Fills an empty data folder with a few books and members for demos:
 *   DATA_DIR=./data node scripts/seed.js
 */

const path = require('path');
const { createStore } = require('../src/lib/store');
const { createClock } = require('../src/lib/clock');
const { createServices } = require('../src/app');

const BOOKS = [
  ['Dune', 'Frank Herbert', 1965],
  ['The Left Hand of Darkness', 'Ursula K. Le Guin', 1969],
  ['A Wizard of Earthsea', 'Ursula K. Le Guin', 1968],
  ['The Hobbit', 'J. R. R. Tolkien', 1937],
  ['Beloved', 'Toni Morrison', 1987],
  ['Middlemarch', 'George Eliot', 1871],
  ['The Remains of the Day', 'Kazuo Ishiguro', 1989],
  ['Pride and Prejudice', 'Jane Austen', 1813],
];

const MEMBERS = [
  ['Rosa Diaz', 'rosa@example.org'],
  ['Tom Okafor', 'tom@example.org'],
  ['Mei Tanaka', 'mei@example.org'],
];

async function main() {
  const dataDir = path.resolve(process.env.DATA_DIR || path.join(__dirname, '..', 'data'));
  const services = createServices({ store: createStore(dataDir), clock: createClock() });
  if ((await services.bookRepository.findAll()).length) {
    console.log(`${dataDir} already has books; nothing to do`);
    return;
  }
  for (const [title, author, year] of BOOKS) {
    await services.bookService.addBook({ title, author, year });
  }
  for (const [name, email] of MEMBERS) {
    await services.memberService.addMember({ name, email });
  }
  console.log(`seeded ${BOOKS.length} books and ${MEMBERS.length} members into ${dataDir}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
