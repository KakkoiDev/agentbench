"""Pure bookmark logic: validation, listing, pagination, ETags, the rate-limit decision. No I/O, no clock reads."""
import math
import re

TAG_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,29}$')
USERNAME_RE = re.compile(r'^[a-z0-9_]{3,30}$')
URL_RE = re.compile(r'^https?://[^\s/?#]+[^\s]*$')
CURSOR_RE = re.compile(r'^b([1-9]\d{0,17})$')
MAX_IMPORT = 500


def validate_bookmark(body):
    """-> (clean {url, title, tags}, None) or (None, fields)."""
    if not isinstance(body, dict):
        return None, {'body': 'must be a JSON object'}
    fields, clean = {}, {}
    url = body.get('url')
    if not isinstance(url, str) or len(url) > 2048 or not URL_RE.fullmatch(url):
        fields['url'] = 'must be an http:// or https:// URL with a host, no spaces, at most 2048 characters'
    else:
        clean['url'] = url
    title = body.get('title')
    if title is not None and (not isinstance(title, str) or len(title.strip()) > 200):
        fields['title'] = 'must be a string of at most 200 characters'
    else:
        clean['title'] = (title or '').strip()
    tags, err = clean_tags(body.get('tags'))
    if err:
        fields['tags'] = err
    clean['tags'] = tags
    if fields:
        return None, fields
    clean['title'] = clean['title'] or clean['url']
    return clean, None


def clean_tags(tags):
    if tags is None:
        return [], None
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        return None, 'must be a list of strings'
    out = sorted({t.strip().lower() for t in tags})
    bad = [t for t in out if not TAG_RE.match(t)]
    if bad:
        return None, f'invalid tag: {bad[0]!r}'
    if len(out) > 10:
        return None, 'at most 10 tags'
    return out, None


def validate_import(body):
    """-> (clean list, None, None) or (None, fields, None) or (None, None, item errors)."""
    if not isinstance(body, list) or not 1 <= len(body) <= MAX_IMPORT:
        return None, {'body': f'must be a JSON array of 1 to {MAX_IMPORT} bookmarks'}, None
    results = [validate_bookmark(b) for b in body]
    errors = [{'index': i, 'fields': f} for i, (_, f) in enumerate(results) if f]
    if errors:
        return None, None, errors
    return [c for c, _ in results], None, None


def validate_user(body):
    if not isinstance(body, dict):
        return None, {'body': 'must be a JSON object'}
    fields = {}
    u, p = body.get('username'), body.get('password')
    if not isinstance(u, str) or not USERNAME_RE.match(u):
        fields['username'] = '3-30 characters from a-z, 0-9 and _'
    if not isinstance(p, str) or len(p) < 8:
        fields['password'] = 'at least 8 characters'
    return (None, fields) if fields else ((u, p), None)


def public(b):
    return {k: b[k] for k in ('id', 'url', 'title', 'tags', 'created_at', 'updated_at')}


def etag(b):
    return f'"{b["id"]}-{b["version"]}"'


def parse_list_query(params):
    """params: [(key, value)] -> (query, None) or (None, fields)."""
    fields = {}
    tags = [v.strip().lower() for k, v in params if k == 'tag']
    q = next((v for k, v in params if k == 'q'), '')
    limit = next((v for k, v in params if k == 'limit'), '20')
    if not re.fullmatch(r'\d{1,3}', limit) or not 1 <= int(limit) <= 100:
        fields['limit'] = 'an integer from 1 to 100'
    cursor = next((v for k, v in params if k == 'cursor'), None)
    before = None
    if cursor is not None:
        m = CURSOR_RE.match(cursor)
        if not m:
            fields['cursor'] = 'not a cursor from this service'
        else:
            before = int(m[1])
    if fields:
        return None, fields
    return dict(tags=tags, q=q.lower(), limit=int(limit), before=before), None


def matches(b, query):
    return (all(t in b['tags'] for t in query['tags'])
            and (not query['q'] or query['q'] in b['title'].lower() or query['q'] in b['url'].lower())
            and (query['before'] is None or b['id'] < query['before']))


def page(bookmarks, query):
    """bookmarks: one user's -> {items, next_cursor}, newest first, keyset pagination on id."""
    found = sorted((b for b in bookmarks if matches(b, query)), key=lambda b: -b['id'])
    items = found[:query['limit']]
    more = len(found) > query['limit']
    return {'items': [public(b) for b in items], 'next_cursor': f"b{items[-1]['id']}" if more else None}


def rate_check(stamps, now, limit, window):
    """stamps: the times of this token's allowed writes. -> (allowed, kept stamps, retry_after seconds)."""
    kept = [t for t in stamps if t > now - window]
    if len(kept) < limit:
        return True, kept + [now], 0
    oldest = kept[-limit]
    return False, kept, max(1, math.ceil(oldest + window - now))
