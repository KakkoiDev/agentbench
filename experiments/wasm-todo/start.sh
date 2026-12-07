#!/bin/sh
# The server build (the app-ladder contract: 127.0.0.1:$PORT, state in $DATA_DIR).
cd "$(dirname "$0")"
go build -o server . && exec ./server
