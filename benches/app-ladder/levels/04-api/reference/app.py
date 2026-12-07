"""Bookmarks JSON API (the effects: HTTP, the state file under $DATA_DIR, the clock). Logic lives in bookmarks.py."""
import hashlib
import hmac
import json
import os
import secrets
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

import bookmarks as B

DATA = Path(os.environ.get('DATA_DIR', 'data'))
STATE_FILE = DATA / 'state.json'
LIMIT = int(os.environ.get('RATE_LIMIT_WRITES', '60'))
WINDOW = int(os.environ.get('RATE_LIMIT_WINDOW', '60'))
LOCK = threading.Lock()
RATE = {}   # token hash -> [monotonic times of allowed writes]

app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)


def load():
    try:
        return json.loads(STATE_FILE.read_text())
    except FileNotFoundError:
        return {'next_bookmark': 1, 'next_user': 1, 'users': {}, 'tokens': {}, 'bookmarks': {}}


def save(state):
    DATA.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=DATA, prefix='.state-')
    with os.fdopen(fd, 'w') as f:
        json.dump(state, f)
    os.replace(tmp, STATE_FILE)


STATE = load()


def now_iso():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')


def thash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def pwhash(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 100_000).hex()


class Fail(Exception):
    def __init__(self, status, code, message, headers=None, **extra):
        self.status, self.code, self.message, self.headers, self.extra = status, code, message, headers or {}, extra


@app.exception_handler(Fail)
def on_fail(request, e):
    return JSONResponse({'error': {'code': e.code, 'message': e.message, **e.extra}}, status_code=e.status, headers=e.headers)


@app.exception_handler(404)
def on_404(request, e):
    return JSONResponse({'error': {'code': 'not_found', 'message': 'no such route'}}, status_code=404)


@app.exception_handler(405)
def on_405(request, e):
    return JSONResponse({'error': {'code': 'not_found', 'message': 'no such route'}}, status_code=405)


def invalid(fields=None, items=None):
    extra = {'fields': fields} if fields else {'items': items}
    return Fail(422, 'validation_error', 'invalid input', **extra)


async def body_of(request):
    raw = await request.body()
    try:
        return json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise Fail(400, 'bad_request', 'the body is not valid JSON') from None


def auth(request):
    """-> (user id, token hash) or raise 401."""
    h = request.headers.get('authorization', '')
    scheme, _, token = h.partition(' ')
    uid = STATE['tokens'].get(thash(token.strip())) if scheme.lower() == 'bearer' and token.strip() else None
    if uid is None:
        raise Fail(401, 'unauthorized', 'a valid bearer token is required', {'WWW-Authenticate': 'Bearer'})
    return uid, thash(token.strip())


def write_auth(request):
    uid, th = auth(request)
    ok, RATE[th], retry = B.rate_check(RATE.get(th, []), time.monotonic(), LIMIT, WINDOW)
    if not ok:
        raise Fail(429, 'rate_limited', 'too many writes', {'Retry-After': str(retry)})
    return uid


def owned(uid, bid):
    b = STATE['bookmarks'].get(bid) if bid.isdigit() else None
    if not b or b['owner'] != uid:
        raise Fail(404, 'not_found', f'no bookmark {bid}')
    return b


def check_if_match(request, b):
    m = request.headers.get('if-match')
    if m is not None and m.strip() != B.etag(b):
        raise Fail(412, 'precondition_failed', 'the bookmark changed (ETag mismatch)')


def with_etag(b, status=200):
    return JSONResponse(B.public(b), status_code=status, headers={'ETag': B.etag(b)})


def create(uid, clean):
    t = now_iso()
    b = dict(clean, id=STATE['next_bookmark'], owner=uid, version=1, created_at=t, updated_at=t)
    STATE['bookmarks'][str(b['id'])] = b
    STATE['next_bookmark'] += 1
    return b


@app.post('/users')
async def new_user(request: Request):
    body = await body_of(request)
    with LOCK:
        up, fields = B.validate_user(body)
        if fields:
            raise invalid(fields)
        u, p = up
        if u in STATE['users']:
            raise Fail(409, 'conflict', 'username taken')
        salt = secrets.token_hex(16)
        user = dict(id=STATE['next_user'], username=u, salt=salt, hash=pwhash(p, salt))
        STATE['users'][u] = user
        STATE['next_user'] += 1
        save(STATE)
    return JSONResponse({'id': user['id'], 'username': u}, status_code=201)


@app.post('/tokens')
async def login(request: Request):
    body = await body_of(request)
    with LOCK:
        if not isinstance(body, dict):
            raise invalid({'body': 'must be a JSON object'})
        u, p = body.get('username'), body.get('password')
        fields = {k: 'required' for k, v in (('username', u), ('password', p)) if not isinstance(v, str) or not v}
        if fields:
            raise invalid(fields)
        user = STATE['users'].get(u)
        if not user or not hmac.compare_digest(user['hash'], pwhash(p, user['salt'])):
            raise Fail(401, 'unauthorized', 'wrong username or password')
        token = secrets.token_urlsafe(32)
        STATE['tokens'][thash(token)] = user['id']
        save(STATE)
    return JSONResponse({'token': token}, status_code=201)


@app.delete('/tokens/current')
def logout(request: Request):
    with LOCK:
        _, th = auth(request)
        del STATE['tokens'][th]
        save(STATE)
    return Response(status_code=204)


@app.post('/bookmarks')
async def post_bookmark(request: Request):
    with LOCK:
        uid = write_auth(request)
    body = await body_of(request)
    with LOCK:
        clean, fields = B.validate_bookmark(body)
        if fields:
            raise invalid(fields)
        b = create(uid, clean)
        save(STATE)
        return with_etag(b, 201)


@app.get('/bookmarks')
def list_bookmarks(request: Request):
    with LOCK:
        uid, _ = auth(request)
        query, fields = B.parse_list_query(list(request.query_params.multi_items()))
        if fields:
            raise invalid(fields)
        return JSONResponse(B.page([b for b in STATE['bookmarks'].values() if b['owner'] == uid], query))


@app.get('/bookmarks/{bid}')
def get_bookmark(bid: str, request: Request):
    with LOCK:
        uid, _ = auth(request)
        return with_etag(owned(uid, bid))


@app.put('/bookmarks/{bid}')
async def put_bookmark(bid: str, request: Request):
    with LOCK:
        uid = write_auth(request)
        b = owned(uid, bid)
        check_if_match(request, b)
    body = await body_of(request)
    with LOCK:
        b = owned(uid, bid)
        check_if_match(request, b)
        clean, fields = B.validate_bookmark(body)
        if fields:
            raise invalid(fields)
        new = dict(b, **clean, version=b['version'] + 1, updated_at=now_iso())
        STATE['bookmarks'][bid] = new
        save(STATE)
        return with_etag(new)


@app.delete('/bookmarks/{bid}')
def delete_bookmark(bid: str, request: Request):
    with LOCK:
        uid = write_auth(request)
        b = owned(uid, bid)
        check_if_match(request, b)
        del STATE['bookmarks'][bid]
        save(STATE)
    return Response(status_code=204)


@app.post('/import')
async def import_bookmarks(request: Request):
    with LOCK:
        uid = write_auth(request)
    body = await body_of(request)
    with LOCK:
        clean, fields, items = B.validate_import(body)
        if fields or items:
            raise invalid(fields, items)
        made = [create(uid, c) for c in clean]
        save(STATE)
    return JSONResponse({'imported': len(made), 'items': [B.public(b) for b in made]}, status_code=201)
