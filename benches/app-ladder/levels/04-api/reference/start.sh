#!/bin/sh
# Bookmarks API on 127.0.0.1:$PORT, state under $DATA_DIR
cd "$(dirname "$0")"
exec python3 -m uvicorn app:app --host 127.0.0.1 --port "${PORT:-8000}" --log-level warning
