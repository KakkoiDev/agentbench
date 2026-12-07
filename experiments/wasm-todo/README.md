# One Go app, on a server and in the browser (WebAssembly)

2026-12-08, owner: "port this 1 file application ... to the web and use it in the front end" (after Laravel Go's beta),
then "OK, do it" to: B's todo app (app-ladder level 01) as a server and in the browser through a service worker; download
size, start-up time, and the same hidden tests against both.

## How it is built

- `todo/todo.go`: the todo list as pure functions (Add, Update, Toggle, Retext, Delete, Filter, Left). No I/O.
- `todo/web.go` + `page.html`: the HTTP contract (`net/http` 1.22+ routing, `html/template`, htmx `hx-boost`), with a
  `Store` interface as the only edge.
- `main.go` (server): a JSON file in `$DATA_DIR`. `start.sh` builds and runs it.
- `main_wasm.go` (browser): the same handler, exported to JavaScript as `goHandle`; the data in the Cache API.
- `web/`: a static site. `index.html` installs `sw.js`, the service worker, which loads `app.wasm` and answers every
  app request (GET pages, form POSTs, 303 redirects, 404s) through Go. Works offline after the first visit.
- `./build.sh` builds `web/app.wasm` (`GOOS=js GOARCH=wasm`, `-s -w`).

## Results (Go 1.27.4, Chromium headless, M-series Mac, files served locally)

| | Server build | Browser build (WASM in a service worker) |
|---|---|---|
| Hidden tests (app-ladder 01-todo, unchanged) | 20/20 | 20/20 |
| Size | 13 MB binary | 12 MB `app.wasm`, 3.1 MB gzipped (+ 17 KB wasm_exec.js, htmx) |
| Start | ~0.4 s first launch of the binary | first visit 0.33 s (install worker, load Go), cold restart 0.16 s (browser closed and reopened, data back) |
| Request (median) | 0.1 ms | 2 ms (page fetch -> worker -> Go -> back) |

The browser run: `browser_tests.py` swaps ladder_test's App/Client/browser so every hidden-test request is a `fetch()`
from the app's page (it goes through the worker into Go), and a restart closes the whole browser and reopens the same
profile, so Go starts cold and the data must come back from the Cache API.

Caveats: files were served from localhost, so the first visit over a real network adds the 3.1 MB download (once; after
that the browser caches it). The service worker can be stopped by the browser when idle; the next request starts Go
again (the 0.16 s above). Tested in Chromium only. TinyGo would make app.wasm much smaller but was not tried.

## Reproduce

    export GOROOT=~/.local/share/agentbench-ladder/go/sdk PATH=$GOROOT/bin:$PATH
    ./build.sh && go build -o server .
    ~/Code/test-core/.venv/bin/python browser_tests.py ../../benches/app-ladder/levels/01-todo/hidden ../../benches/app-ladder/ladder_test.py web
