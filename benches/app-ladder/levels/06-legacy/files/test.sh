#!/bin/sh
# Runs the test suite (node --test) with the same Node.js start.sh uses.
cd "$(dirname "$0")"
. ./scripts/find-node.sh
exec "$NODE" --test "$@"
