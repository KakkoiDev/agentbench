"""The app-ladder's hidden tests for 01-todo against the browser build (WebAssembly in a service worker), unchanged.

ladder_test's App, Client and browser() are swapped before the tests load:
  App      a static file server for web/ plus a Chromium with a persistent profile; start = open the app and wait until the
           service worker runs Go; restart = close the browser and reopen it on the same profile (the worker and the Go
           program start cold, the data comes back from the Cache API)
  Client   each request is a fetch() from the app's page, so it goes through the service worker into Go's handler
  browser  pages in that same browser (same profile, same data)
Prints the hidden tests' result and timings (first visit, cold restart, request latency).

    GRADER_PY browser_tests.py HIDDEN_TESTS_DIR LADDER_TEST_PY WEB_DIR
"""
import functools
import http.server
import json
import shutil
import socketserver
import statistics
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

hidden, ladder_test_py, web = map(Path, sys.argv[1:4])
work = Path(tempfile.mkdtemp())
shutil.copytree(hidden, work / 'tests')
shutil.copy(ladder_test_py, work / 'tests/ladder_test.py')
sys.path.insert(0, str(work / 'tests'))
import ladder_test as LT   # noqa: E402
from playwright.sync_api import sync_playwright   # noqa: E402

PW = sync_playwright().start()
TIMES = dict(first_visit=[], cold_restart=[], request=[])
CURRENT = {}


class Static(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache')
        super().end_headers()

    def log_message(self, *a):
        pass


class WasmApp:
    def __init__(self, data_dir, **env):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.port = LT.free_port()
        self.url = f'http://127.0.0.1:{self.port}'
        self.ctx = None
        self.log = open('/dev/null', 'w')
        handler = functools.partial(Static, directory=str(web))
        self.httpd = socketserver.ThreadingTCPServer(('127.0.0.1', self.port), handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def start(self, timeout=60):
        first = not (self.data_dir / 'profile').exists()
        t0 = time.time()
        self.ctx = PW.chromium.launch_persistent_context(str(self.data_dir / 'profile'), headless=True, args=LT.BROWSER_ARGS)
        self.page = self.ctx.new_page()
        self.page.goto(self.url + '/')
        self.page.wait_for_selector('[data-testid="new-todo-form"]', timeout=timeout * 1000)   # Go answered through the worker
        TIMES['first_visit' if first else 'cold_restart'].append(time.time() - t0)
        CURRENT['app'] = self
        return self

    def stop(self):
        if self.ctx:
            self.ctx.close()
            self.ctx = None

    def restart(self):
        self.stop()
        if self.log.closed:
            self.log = open('/dev/null', 'w')
        return self.start()

    def tail(self):
        return ''


FETCH = '''async ([m, url, body, ct, follow]) => {
  const h = {}; if (ct) h['Content-Type'] = ct;
  const r = await fetch(url, {method: m, body: body === null ? undefined : body, headers: h, redirect: follow ? 'follow' : 'manual'});
  const headers = {}; r.headers.forEach((v, k) => headers[k] = v);
  return {status: r.status, url: r.url, text: await r.text(), headers};
}'''


class WasmClient:
    def __init__(self, base):
        self.base = base

    def request(self, method, path, form=None, json_body=None, headers=None, follow=True):
        import urllib.parse
        body, ct = None, None
        if form is not None:
            body, ct = urllib.parse.urlencode(form, doseq=True), 'application/x-www-form-urlencoded'
        if json_body is not None:
            body, ct = json.dumps(json_body), 'application/json'
        t0 = time.time()
        r = CURRENT['app'].page.evaluate(FETCH, [method, self.base + path, body, ct, follow])
        TIMES['request'].append(time.time() - t0)
        return LT.Response(r['status'], r['headers'], r['text'], r['url'])

    def get(self, path, **kw):
        return self.request('GET', path, **kw)

    def post(self, path, form=None, **kw):
        return self.request('POST', path, form=form, **kw)


class SameBrowser:
    """browser(): new pages in the app's own browser, so they see its data and its service worker."""
    def __enter__(self):
        self.pages = []
        return self

    def new_page(self):
        p = CURRENT['app'].ctx.new_page()
        self.pages.append(p)
        return p

    def __exit__(self, *a):
        for p in self.pages:
            p.close()


LT.App, LT.Client, LT.browser = WasmApp, WasmClient, SameBrowser
_stop = LT.AppTest.tearDownClass.__func__


def _teardown(cls):
    _stop(cls)
    cls.app.httpd.shutdown()


LT.AppTest.tearDownClass = classmethod(_teardown)

suite = unittest.defaultTestLoader.discover(str(work / 'tests'), pattern='test_*.py')
res = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
bad = len(res.failures) + len(res.errors) + len(res.skipped)
ms = lambda xs: f'{statistics.median(xs) * 1000:.0f} ms (n={len(xs)})' if xs else '-'
print(json.dumps(dict(passed=res.testsRun - bad, total=res.testsRun, first_visit=ms(TIMES['first_visit']),
                      cold_restart=ms(TIMES['cold_restart']), request_median=ms(TIMES['request']))))
PW.stop()
shutil.rmtree(work, ignore_errors=True)
