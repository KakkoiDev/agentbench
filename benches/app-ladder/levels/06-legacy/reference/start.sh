#!/bin/sh
# Runs Shelfwise on 127.0.0.1:$PORT with its data under $DATA_DIR.
cd "$(dirname "$0")"
. ./scripts/find-node.sh
exec "$NODE" server.js
