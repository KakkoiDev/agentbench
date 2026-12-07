'use strict';

/**
 * The JSON-file store: everything lives in $DATA_DIR/library.json as
 *
 *   { "counters": { "books": 3, ... }, "books": [ ... ], "members": [ ... ], ... }
 *
 * A collection is an array of records with an integer `id`. Collections are
 * created on first insert. Reads come from memory; every change rewrites the
 * file atomically (temp file + rename). Writes are queued, so concurrent
 * requests never interleave.
 *
 * Only repositories use the store.
 */

const fs = require('fs');
const path = require('path');

const FILE_NAME = 'library.json';

function createStore(dataDir) {
  const file = path.join(dataDir, FILE_NAME);
  let data = null;
  let queue = Promise.resolve();

  async function load() {
    if (data) return data;
    await fs.promises.mkdir(dataDir, { recursive: true });
    try {
      data = JSON.parse(await fs.promises.readFile(file, 'utf8'));
    } catch (err) {
      if (err.code !== 'ENOENT') throw err;
      data = { counters: {} };
    }
    data.counters = data.counters || {};
    return data;
  }

  function persist() {
    const snapshot = JSON.stringify(data, null, 2);
    queue = queue.then(async () => {
      const tmp = `${file}.${process.pid}.tmp`;
      await fs.promises.writeFile(tmp, snapshot);
      await fs.promises.rename(tmp, file);
    });
    return queue;
  }

  function collection(name) {
    if (!data[name]) data[name] = [];
    return data[name];
  }

  const copy = (record) => (record ? JSON.parse(JSON.stringify(record)) : null);

  return {
    async all(name) {
      await load();
      return collection(name).map(copy);
    },

    async find(name, id) {
      await load();
      return copy(collection(name).find((r) => r.id === id));
    },

    async insert(name, record) {
      await load();
      const id = (data.counters[name] || 0) + 1;
      data.counters[name] = id;
      const stored = { id, ...record };
      collection(name).push(stored);
      await persist();
      return copy(stored);
    },

    async update(name, id, changes) {
      await load();
      const record = collection(name).find((r) => r.id === id);
      if (!record) return null;
      Object.assign(record, changes, { id });
      await persist();
      return copy(record);
    },

    async remove(name, id) {
      await load();
      const list = collection(name);
      const index = list.findIndex((r) => r.id === id);
      if (index === -1) return false;
      list.splice(index, 1);
      await persist();
      return true;
    },
  };
}

module.exports = { createStore };
