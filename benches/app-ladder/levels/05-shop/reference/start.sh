#!/bin/sh
cd "$(dirname "$0")"
exec python3 -m uvicorn shop.main:app --host 127.0.0.1 --port "${PORT:-18080}" --log-level warning
