'use strict';

const path = require('path');
const { createApp } = require('./src/app');

const port = Number(process.env.PORT || 3000);
const host = process.env.HOST || '127.0.0.1';
const dataDir = path.resolve(process.env.DATA_DIR || path.join(__dirname, 'data'));

const { server } = createApp({ dataDir });

server.listen(port, host, () => {
  console.log(`Shelfwise on http://${host}:${port} (data in ${dataDir})`);
});

function shutdown() {
  server.close(() => process.exit(0));
  setTimeout(() => process.exit(0), 2000).unref();
}

process.on('SIGTERM', shutdown);
process.on('SIGINT', shutdown);
