"""Helpers for the app-ladder hidden tests (run by the grader, outside the sandbox, with GRADER_PY: test-core's venv, which
has Playwright and Chromium). Every hidden test file does `from ladder_test import *`.

The app under test is the model's workspace, copied to APP_DIR. Contracts every level states in its spec:
  web levels   `start.sh` at the root starts the app on 127.0.0.1:$PORT (any language; the runtime's python3 has FastAPI,
               uvicorn, Jinja2, python-multipart, toolz); state lives under $DATA_DIR (the grader gives each test class a
               fresh one); elements tests read are marked data-testid; forms use the field names the spec gives
  cli levels   an executable at the root (the spec names it) that reads and writes only what the spec says

Test names carry their milestone: test_m1_..., test_m2_..., so the report shows where a model stopped.
"""
import http.cookiejar
import json
import os
import re
import signal
import socket
import subprocess
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

APP_DIR = Path(os.environ.get('APP_DIR', '.')).resolve()
RUNTIME = Path(os.environ.get('LADDER_RUNTIME', Path.home() / '.local/share/agentbench-ladder/runtime'))
BROWSER_ARGS = ['--use-mock-keychain', '--password-store=basic']


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def app_env(**extra):
    """The environment the app runs in: the ladder runtime's python3 first on PATH."""
    extra_path = os.environ.get('LADDER_APP_PATH', '')   # a stack's tools (stacks.py), e.g. its Go SDK
    env = dict(os.environ, PATH=f"{extra_path + ':' if extra_path else ''}{RUNTIME / 'bin'}:/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin",
               PYTHONDONTWRITEBYTECODE='1', **json.loads(os.environ.get('LADDER_APP_ENV') or '{}'))
    env.pop('PYTHONPATH', None)
    env.update({k: str(v) for k, v in extra.items()})
    return env


class App:
    """`sh start.sh` with PORT and DATA_DIR; waits until the port answers (up to 60 s)."""

    def __init__(self, data_dir, **env):
        self.port = free_port()
        self.url = f'http://127.0.0.1:{self.port}'
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.env = app_env(PORT=self.port, DATA_DIR=self.data_dir, **env)
        self.proc = None

    def start(self, timeout=None):
        timeout = timeout or int(os.environ.get('LADDER_START_TIMEOUT', '60'))   # a Go stack builds in start.sh
        if not (APP_DIR / 'start.sh').exists():
            raise unittest.SkipTest('no start.sh at the project root')
        self.log = open(self.data_dir.parent / f'app-{self.port}.log', 'w')
        self.proc = subprocess.Popen(['sh', 'start.sh'], cwd=APP_DIR, env=self.env, stdout=self.log, stderr=subprocess.STDOUT,
                                     start_new_session=True)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc.poll() is not None:
                raise AssertionError(f'start.sh exited with {self.proc.returncode}: {self.tail()}')
            try:
                with socket.create_connection(('127.0.0.1', self.port), timeout=1):
                    return self
            except OSError:
                time.sleep(0.3)
        raise AssertionError(f'the app did not listen on $PORT within {timeout}s: {self.tail()}')

    def tail(self):
        try:
            return (self.data_dir.parent / f'app-{self.port}.log').read_text(errors='replace')[-1500:]
        except OSError:
            return ''

    def stop(self):
        log = getattr(self, 'log', None)
        try:
            self._stop()
        finally:
            if log and not log.closed:   # an unclosed log's ResourceWarning splits the "... ok" line the milestone count reads
                log.close()

    def _stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
                self.proc.wait(timeout=10)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                try:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

    def restart(self):
        self.stop()
        return self.start()


class Response:
    def __init__(self, status, headers, body, url):
        self.status, self.headers, self.text, self.url = status, headers, body, url

    def json(self):
        return json.loads(self.text)

    def testids(self, tid):
        return testids(self.text, tid)


class Client:
    """HTTP with a cookie jar (one per user); follows redirects; never raises on 4xx/5xx."""

    def __init__(self, base):
        self.base = base
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def request(self, method, path, form=None, json_body=None, headers=None, follow=True):
        data, h = None, dict(headers or {})
        if form is not None:
            data = urllib.parse.urlencode(form, doseq=True).encode()
            h.setdefault('Content-Type', 'application/x-www-form-urlencoded')
        if json_body is not None:
            data = json.dumps(json_body).encode()
            h.setdefault('Content-Type', 'application/json')
        req = urllib.request.Request(self.base + path, data=data, headers=h, method=method)
        opener = self.opener if follow else urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar), NoRedirect())
        try:
            with opener.open(req, timeout=30) as r:
                return Response(r.status, dict(r.headers), r.read().decode('utf-8', 'replace'), r.geturl())
        except urllib.error.HTTPError as e:
            return Response(e.code, dict(e.headers or {}), e.read().decode('utf-8', 'replace'), self.base + path)

    def get(self, path, **kw):
        return self.request('GET', path, **kw)

    def post(self, path, form=None, **kw):
        return self.request('POST', path, form=form, **kw)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class _TestIds(HTMLParser):
    def __init__(self, tid):
        super().__init__()
        self.tid, self.depth, self.found, self.cur, self.attrs = tid, 0, [], [], []

    VOID = ('input', 'img', 'br', 'meta', 'link', 'hr', 'source', 'wbr', 'area', 'base', 'col', 'embed', 'param', 'track')

    def handle_startendtag(self, tag, attrs):   # <x/>: opens and closes at once
        self.handle_starttag(tag, attrs, closed=True)

    def handle_starttag(self, tag, attrs, closed=False):
        a = dict(attrs)
        if self.depth:
            if tag not in self.VOID and not closed:   # a void tag inside never gets an end tag
                self.depth += 1
        elif a.get('data-testid') == self.tid:
            self.depth, self.cur, self.attrs = 1, [], a
            if tag in self.VOID or closed:   # void elements: their value is the text
                self.found.append(dict(text=a.get('value', ''), attrs=a))
                self.depth = 0

    def handle_endtag(self, tag):
        if self.depth:
            self.depth -= 1
            if not self.depth:
                self.found.append(dict(text=' '.join(''.join(self.cur).split()), attrs=self.attrs))

    def handle_data(self, data):
        if self.depth:
            self.cur.append(data)


def testids(html, tid):
    """Every element with data-testid=tid: [{text, attrs}] (text: its whole text, whitespace collapsed)."""
    p = _TestIds(tid)
    p.feed(html)
    return p.found


def cents(text):
    """'$12.50', '12.50', '1,234.00 €' -> 1250 / 123400 (the last amount in the text)."""
    m = re.findall(r'-?\d[\d,]*(?:\.\d{1,2})?', text or '')
    if not m:
        return None
    v = m[-1].replace(',', '')
    return round(float(v) * 100)


class Cli:
    """Runs the level's executable in a working folder of its own."""

    def __init__(self, exe, workdir, **env):
        self.exe, self.workdir = APP_DIR / exe, Path(workdir)
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.env = app_env(**env)

    def __call__(self, *args, input=None, timeout=30, **env):
        if not self.exe.exists():
            raise unittest.SkipTest(f'no {self.exe.name} at the project root')
        r = subprocess.run([str(self.exe), *map(str, args)], cwd=self.workdir, env={**self.env, **{k: str(v) for k, v in env.items()}},
                           input=input, capture_output=True, text=True, timeout=timeout)
        return r


def browser():
    """A Playwright Chromium (headless) for UI tests: `with browser() as b: page = b.new_page()`."""
    from playwright.sync_api import sync_playwright

    class _B:
        def __enter__(self):
            self.pw = sync_playwright().start()
            self.b = self.pw.chromium.launch(args=BROWSER_ARGS)
            return self.b

        def __exit__(self, *a):
            self.b.close()
            self.pw.stop()
    return _B()


class AppTest(unittest.TestCase):
    """A test class with one app (fresh data) for all its tests: self.app, self.client()."""
    ENV = {}

    @classmethod
    def setUpClass(cls):
        import tempfile
        cls._tmp = tempfile.TemporaryDirectory()
        cls.app = App(Path(cls._tmp.name) / 'data', **cls.ENV)
        try:
            cls.app.start()
        except BaseException:   # unittest skips tearDownClass when setUpClass fails: never leave the app running
            cls.app.stop()
            cls._tmp.cleanup()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.app.stop()
        cls._tmp.cleanup()

    def client(self):
        return Client(self.app.url)
