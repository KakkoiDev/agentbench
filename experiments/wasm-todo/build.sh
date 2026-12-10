#!/bin/sh
# The browser build: web/ becomes a static site (index.html, sw.js, wasm_exec.js, app.wasm, htmx) that runs the app offline.
cd "$(dirname "$0")"
GOOS=js GOARCH=wasm go build -trimpath -ldflags="-s -w" -o web/app.wasm .
