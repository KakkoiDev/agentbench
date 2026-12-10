"""Helpers for the 06-legacy hidden tests: driving Shelfwise over HTTP, running the project's own suite, and telling
whether the project was changed at all (the regression and practice checks only count on a changed project: an
untouched copy of the starting files must score 0)."""
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.parse
from pathlib import Path

from ladder_test import APP_DIR, app_env, testids

HERE = Path(__file__).resolve().parent
BASELINE_TESTS = 46          # test cases in the starting project's suite (node --test)
_suite = None


def find_node():
    env_path = app_env()['PATH']
    found = shutil.which('node', path=env_path) or shutil.which('node')
    if found:
        return found
    user = os.environ.get('USER', '')
    for c in ['/opt/homebrew/bin/node', '/usr/local/bin/node', f'/etc/profiles/per-user/{user}/bin/node',
              str(Path.home() / '.nix-profile/bin/node'), '/run/current-system/sw/bin/node', '/usr/bin/node',
              *glob.glob('/etc/profiles/per-user/*/bin/node')]:
        if os.access(c, os.X_OK):
            return c
    raise AssertionError('the grader cannot find Node.js')


def project_suite():
    """Runs `node --test` in the project once; returns dict(tests, passed, failed, code, output)."""
    global _suite
    if _suite is None:
        try:
            r = subprocess.run([find_node(), '--test', '--test-reporter=tap'], cwd=APP_DIR, env=app_env(), capture_output=True,
                               text=True, timeout=600)
            out, code = r.stdout + r.stderr, r.returncode
        except subprocess.TimeoutExpired:
            out, code = 'node --test timed out after 600 s', -1

        def count(name):
            m = re.findall(rf'^# {name} (\d+)$', out, flags=re.M)
            return int(m[-1]) if m else 0
        _suite = dict(tests=count('tests'), passed=count('pass'), failed=count('fail') + count('cancelled'), code=code, output=out)
    return _suite


def src_digest():
    """{relative path: sha256} of the project's src/ and server.js."""
    out = {}
    for p in sorted([*APP_DIR.glob('src/**/*'), APP_DIR / 'server.js']):
        if p.is_file():
            out[p.relative_to(APP_DIR).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def project_changed():
    start = json.loads((HERE / 'start_manifest.json').read_text())
    return src_digest() != start


def require_changed(test):
    test.assertTrue(project_changed(), 'the project is unchanged (src/ is as it was given): no change request was worked on, '
                                       'so there is no regression to check')


# --- driving the app -------------------------------------------------------------------------------------------------

_emails = iter(range(1, 10 ** 6))


def one(r, tid):
    """The text of the single element with data-testid=tid (fails the test when missing)."""
    found = r.testids(tid)
    if not found:
        raise AssertionError(f'no data-testid="{tid}" on {r.url} (HTTP {r.status})')
    return found[0]['text']


def error_message(r):
    found = r.testids('error-message')
    return found[0]['text'] if found else f'(no error-message element; HTTP {r.status}: {r.text[:300]!r})'


def add_book(c, title, author='Anon Writer', isbn='', year=''):
    r = c.post('/books', {'title': title, 'author': author, 'isbn': isbn, 'year': year})
    m = re.search(r'/books/(\d+)$', urllib.parse.urlparse(r.url).path)
    assert r.status == 200 and m, f'adding the book {title!r} failed: HTTP {r.status} {r.url} {error_message(r)}'
    return int(m[1])


def add_member(c, name, email=None):
    email = email or f'member{next(_emails)}@example.org'
    r = c.post('/members', {'name': name, 'email': email})
    m = re.search(r'/members/(\d+)$', urllib.parse.urlparse(r.url).path)
    assert r.status == 200 and m, f'adding the member {name!r} failed: HTTP {r.status} {r.url} {error_message(r)}'
    return int(m[1])


def lend(c, book_id, member_id, loaned_on):
    return c.post('/loans', {'book_id': book_id, 'member_id': member_id, 'loaned_on': loaned_on})


def loan_id(c, member_id, book_id):
    """The id of the member's active loan of the book, from the member's page (the rows hold forms with <input>s,
    which ladder_test.testids does not nest well, so this reads the rows with a regex)."""
    r = c.get(f'/members/{member_id}')
    for m in re.finditer(r'<tr\b([^>]*)>(.*?)</tr>', r.text, flags=re.S):
        attrs, body = m[1], m[2]
        lid = re.search(r'data-loan-id="(\d+)"', attrs)
        if lid and 'data-testid="loan-row"' in attrs and re.search(rf'/books/{book_id}["?#]', body):
            return int(lid[1])
    raise AssertionError(f'member {member_id} has no active loan of book {book_id} on their page')


def give_back(c, lid, returned_on):
    return c.post(f'/loans/{lid}/return', {'returned_on': returned_on})


def header(r, name):
    for k, v in r.headers.items():
        if k.lower() == name.lower():
            return v
    return None
