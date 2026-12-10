"""Hidden tests for level 04-api: the bookmarks JSON API (contract in spec.md).

m1, m2 and m4 tests make a user and a token when POST /users exists and otherwise go on without a token, so a model
that has not reached m3 is graded on those milestones the same. Their data then is shared by the tests of a class, so
each test works with its own unique words and tags."""
import itertools
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from ladder_test import *

PASSWORD = 'correct horse 42'
N = itertools.count(1)


def uniq(prefix='w'):
    return f'{prefix}{next(N)}x{int(time.time() * 1000) % 100000}'


def header(r, name):
    return next((v for k, v in r.headers.items() if k.lower() == name.lower()), None)


class Api:
    """One user's HTTP session: sends its bearer token (if it has one) with every request."""

    def __init__(self, base, token=None):
        self.base, self.token = base, token
        self.c = Client(base)

    def headers(self, extra=None):
        h = {'Authorization': f'Bearer {self.token}'} if self.token else {}
        return {**h, **(extra or {})}

    def call(self, method, path, body=None, headers=None, raw=None):
        if raw is None:
            return self.c.request(method, path, json_body=body, headers=self.headers(headers))
        req = urllib.request.Request(self.base + path, data=raw.encode(), method=method,
                                     headers={'Content-Type': 'application/json', **self.headers(headers)})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return Response(r.status, dict(r.headers), r.read().decode('utf-8', 'replace'), self.base + path)
        except urllib.error.HTTPError as e:
            return Response(e.code, dict(e.headers or {}), e.read().decode('utf-8', 'replace'), self.base + path)

    def get(self, path, **kw):
        return self.call('GET', path, **kw)

    def post(self, path, body=None, **kw):
        return self.call('POST', path, body, **kw)

    def put(self, path, body=None, **kw):
        return self.call('PUT', path, body, **kw)

    def delete(self, path, **kw):
        return self.call('DELETE', path, **kw)

    def list(self, **params):
        q = urllib.parse.urlencode([(k, x) for k, v in params.items() for x in (v if isinstance(v, list) else [v])])
        return self.get('/bookmarks' + (f'?{q}' if q else ''))


class ApiTest(AppTest):
    def restart(self):
        # App.start opens a new log without closing the old one: the ResourceWarning would split the "... ok" line
        self.app.stop()
        self.app.log.close()
        self.app.start()

    def signup(self, name=None):
        name = name or uniq('u')
        r = Client(self.app.url).request('POST', '/users', json_body={'username': name, 'password': PASSWORD})
        return name, r

    def login(self, name, password=PASSWORD):
        return Client(self.app.url).request('POST', '/tokens', json_body={'username': name, 'password': password})

    def user(self):
        """A user with a token (m3 required)."""
        name, r = self.signup()
        self.assertEqual(r.status, 201, f'POST /users: {r.status} {r.text}')
        t = self.login(name)
        self.assertEqual(t.status, 201, f'POST /tokens: {t.status} {t.text}')
        api = Api(self.app.url, t.json()['token'])
        api.name = name
        return api

    def maybe_user(self):
        """A user with a token when the app has users (m3), else a plain session."""
        name, r = self.signup()
        if r.status == 201:
            t = self.login(name)
            if t.status == 201:
                api = Api(self.app.url, t.json().get('token'))
                api.name = name
                return api
        return Api(self.app.url)

    def assertError(self, r, status, code, fields=None):
        self.assertEqual(r.status, status, f'wanted {status} {code}, got {r.status}: {r.text[:300]}')
        try:
            e = r.json()['error']
        except (ValueError, KeyError, TypeError):
            self.fail(f'the error body is not {{"error": {{...}}}}: {r.text[:300]}')
        self.assertEqual(e.get('code'), code, r.text[:300])
        self.assertTrue(isinstance(e.get('message'), str) and e['message'], 'error.message: a non-empty string')
        if fields is not None:
            self.assertEqual(set(e.get('fields') or {}), set(fields), r.text[:300])
        return e

    def create(self, api, **body):
        r = api.post('/bookmarks', body)
        self.assertEqual(r.status, 201, f'POST /bookmarks {body}: {r.status} {r.text[:300]}')
        return r.json()

    def all_pages(self, api, **params):
        items, cursor, seen = [], None, 0
        while True:
            r = api.list(**params, **({'cursor': cursor} if cursor else {}))
            self.assertEqual(r.status, 200, r.text[:300])
            page = r.json()
            items += page['items']
            cursor = page['next_cursor']
            seen += 1
            if cursor is None or seen > 50:
                return items


class M1Crud(ApiTest):
    def test_m1_create_and_get(self):
        api = self.maybe_user()
        b = self.create(api, url='https://example.com/a?x=1', title='  Example  ', color='ignored')
        self.assertIsInstance(b['id'], int)
        self.assertEqual((b['url'], b['title'], b['tags']), ('https://example.com/a?x=1', 'Example', []))
        self.assertTrue(b['created_at'] and b['updated_at'])
        r = api.get(f"/bookmarks/{b['id']}")
        self.assertEqual(r.status, 200, r.text)
        self.assertEqual(r.json(), b)
        b2 = self.create(api, url='http://localhost:8000/docs')
        self.assertEqual(b2['title'], 'http://localhost:8000/docs', 'no title: the title is the url')
        self.assertEqual(b2['id'], b['id'] + 1)
        self.assertEqual(self.create(api, url='https://x.org', title='   ')['title'], 'https://x.org')

    def test_m1_validation(self):
        api = self.maybe_user()
        for bad in ('example.com', 'ftp://example.com', 'http://', 'https:// example.com', 'https://a.com/b c', 42, None,
                    'https://e.com/' + 'a' * 2040):
            self.assertError(api.post('/bookmarks', {'url': bad, 'title': 'x'}), 422, 'validation_error', ['url'])
        self.assertError(api.post('/bookmarks', {'title': 'no url'}), 422, 'validation_error', ['url'])
        self.assertError(api.post('/bookmarks', {'url': 'nope', 'title': 7}), 422, 'validation_error', ['url', 'title'])
        self.assertError(api.post('/bookmarks', {'url': 'https://e.com', 'title': 'x' * 201}), 422, 'validation_error', ['title'])
        self.assertError(api.post('/bookmarks', ['https://e.com']), 422, 'validation_error')
        self.assertEqual(self.create(api, url='https://e.com', title='t' * 200)['title'], 't' * 200)
        self.assertError(api.call('POST', '/bookmarks', raw='{"url": "https://e.com",'), 400, 'bad_request')

    def test_m1_put(self):
        api = self.maybe_user()
        b = self.create(api, url='https://old.example.com', title='Old')
        r = api.put(f"/bookmarks/{b['id']}", {'url': 'https://new.example.com/', 'title': 'New'})
        self.assertEqual(r.status, 200, r.text)
        n = r.json()
        self.assertEqual((n['id'], n['url'], n['title'], n['created_at']), (b['id'], 'https://new.example.com/', 'New', b['created_at']))
        self.assertEqual(api.get(f"/bookmarks/{b['id']}").json()['title'], 'New')
        r = api.put(f"/bookmarks/{b['id']}", {'url': 'https://new.example.com/2'})
        self.assertEqual(r.json()['title'], 'https://new.example.com/2')
        self.assertError(api.put(f"/bookmarks/{b['id']}", {'url': 'bad'}), 422, 'validation_error', ['url'])
        self.assertEqual(api.get(f"/bookmarks/{b['id']}").json()['url'], 'https://new.example.com/2', 'a failed PUT changes nothing')
        self.assertError(api.put('/bookmarks/987654', {'url': 'https://e.com'}), 404, 'not_found')

    def test_m1_delete(self):
        api = self.maybe_user()
        b = self.create(api, url='https://gone.example.com')
        r = api.delete(f"/bookmarks/{b['id']}")
        self.assertEqual(r.status, 204, r.text)
        self.assertEqual(r.text, '')
        self.assertError(api.get(f"/bookmarks/{b['id']}"), 404, 'not_found')
        self.assertError(api.delete(f"/bookmarks/{b['id']}"), 404, 'not_found')
        self.assertError(api.get('/bookmarks/abc'), 404, 'not_found')
        self.assertNotIn(b['id'], [x['id'] for x in api.list().json()['items']])
        self.assertGreater(self.create(api, url='https://next.example.com')['id'], b['id'], 'ids are never reused')

    def test_m1_list_newest_first(self):
        api = self.maybe_user()
        mine = [self.create(api, url=f'https://list.example.com/{i}')['id'] for i in range(3)]
        r = api.list()
        self.assertEqual(r.status, 200, r.text)
        page = r.json()
        self.assertIn('next_cursor', page)
        ids = [x['id'] for x in page['items'] if x['id'] in mine]
        self.assertEqual(ids, sorted(mine, reverse=True))
        all_ids = [x['id'] for x in page['items']]
        self.assertEqual(all_ids, sorted(all_ids, reverse=True))


class M1Restart(ApiTest):
    def test_m1_survives_restart(self):
        api = self.maybe_user()
        b = self.create(api, url='https://keep.example.com', title='Keep me')
        self.restart()
        if api.token:   # tokens surviving restarts is m3's business: log in again
            t = self.login(api.name)
            if t.status == 201:
                api.token = t.json()['token']
        r = api.get(f"/bookmarks/{b['id']}")
        self.assertEqual(r.status, 200, r.text)
        self.assertEqual(r.json()['title'], 'Keep me')
        self.assertGreater(self.create(api, url='https://after.example.com')['id'], b['id'])


class M2TagsSearchPages(ApiTest):
    def test_m2_tags_normalized(self):
        api = self.maybe_user()
        b = self.create(api, url='https://t.example.com', tags=[' Python', 'web', 'python', 'A-1'])
        self.assertEqual(b['tags'], ['a-1', 'python', 'web'])
        self.assertEqual(api.get(f"/bookmarks/{b['id']}").json()['tags'], ['a-1', 'python', 'web'])
        r = api.put(f"/bookmarks/{b['id']}", {'url': 'https://t.example.com', 'tags': ['x']})
        self.assertEqual(r.json()['tags'], ['x'])
        r = api.put(f"/bookmarks/{b['id']}", {'url': 'https://t.example.com'})
        self.assertEqual(r.json()['tags'], [])
        ten = [f't{i}' for i in range(10)]
        self.assertEqual(self.create(api, url='https://t.example.com', tags=ten + ['T0'])['tags'], sorted(ten))

    def test_m2_bad_tags(self):
        api = self.maybe_user()
        for bad in ('python', ['bad tag'], ['-x'], [''], [1], ['a' * 31], [f't{i}' for i in range(11)]):
            self.assertError(api.post('/bookmarks', {'url': 'https://e.com', 'tags': bad}), 422, 'validation_error', ['tags'])

    def test_m2_filter_by_tag(self):
        api = self.maybe_user()
        a, b = uniq('ta'), uniq('tb')
        x = self.create(api, url='https://f.example.com/1', tags=[a])
        y = self.create(api, url='https://f.example.com/2', tags=[a, b])
        self.create(api, url='https://f.example.com/3', tags=[b])
        self.create(api, url='https://f.example.com/4')
        self.assertEqual([i['id'] for i in api.list(tag=a).json()['items']], [y['id'], x['id']])
        self.assertEqual([i['id'] for i in api.list(tag=a.upper()).json()['items']], [y['id'], x['id']])
        self.assertEqual([i['id'] for i in api.list(tag=[a, b]).json()['items']], [y['id']])
        self.assertEqual(api.list(tag=uniq('none')).json(), {'items': [], 'next_cursor': None})

    def test_m2_search(self):
        api = self.maybe_user()
        w = uniq('zq')
        t1 = self.create(api, url='https://s.example.com/1', title=f'All about {w.upper()} things')
        t2 = self.create(api, url=f'https://s.example.com/{w}/page', title='Something else', tags=['keep'])
        self.create(api, url='https://s.example.com/3', title='Unrelated')
        t4 = self.create(api, url='https://s.example.com/4', title=f'a.c{w}')
        t5 = self.create(api, url='https://s.example.com/5', title=f'abc{w}x')
        got = [i['id'] for i in api.list(q=w).json()['items']]
        self.assertEqual(got, [t5['id'], t4['id'], t2['id'], t1['id']])
        self.assertEqual([i['id'] for i in api.list(q=f'a.c{w}').json()['items']], [t4['id']], 'q is a plain substring')
        self.assertEqual([i['id'] for i in api.list(q=w, tag='keep').json()['items']], [t2['id']])

    def test_m2_pagination(self):
        api = self.maybe_user()
        tag = uniq('pg')
        ids = [self.create(api, url=f'https://p.example.com/{i}', tags=[tag])['id'] for i in range(7)]
        sizes, cursor, got = [], None, []
        for _ in range(5):
            r = api.list(tag=tag, limit=3, **({'cursor': cursor} if cursor else {}))
            self.assertEqual(r.status, 200, r.text)
            page = r.json()
            sizes.append(len(page['items']))
            got += [i['id'] for i in page['items']]
            cursor = page['next_cursor']
            if cursor is None:
                break
            self.assertIsInstance(cursor, str)
        self.assertEqual(sizes, [3, 3, 1])
        self.assertEqual(got, sorted(ids, reverse=True))
        self.assertEqual(len(api.list(tag=tag).json()['items']), 7, 'the default limit is 20')
        for bad in ('0', '101', 'abc', '-1'):
            self.assertError(api.list(limit=bad), 422, 'validation_error', ['limit'])
        self.assertError(api.list(cursor='garbage-!!'), 422, 'validation_error', ['cursor'])

    def test_m2_pagination_stable(self):
        api = self.maybe_user()
        tag = uniq('st')
        ids = [self.create(api, url=f'https://st.example.com/{i}', tags=[tag])['id'] for i in range(6)]
        p1 = api.list(tag=tag, limit=2).json()
        got = [i['id'] for i in p1['items']]
        self.assertEqual(got, [ids[5], ids[4]])
        new = [self.create(api, url=f'https://st.example.com/new{i}', tags=[tag])['id'] for i in range(2)]
        self.assertEqual(api.delete(f'/bookmarks/{ids[2]}').status, 204)
        cursor = p1['next_cursor']
        while cursor:
            page = api.list(tag=tag, limit=2, cursor=cursor).json()
            got += [i['id'] for i in page['items']]
            cursor = page['next_cursor']
        self.assertEqual(got, [ids[5], ids[4], ids[3], ids[1], ids[0]])
        self.assertEqual([i['id'] for i in self.all_pages(api, tag=tag, limit=2)], [new[1], new[0], ids[5], ids[4], ids[3], ids[1], ids[0]])


class M3Users(ApiTest):
    def test_m3_signup_and_login(self):
        name, r = self.signup()
        self.assertEqual(r.status, 201, r.text)
        self.assertEqual(r.json()['username'], name)
        self.assertIsInstance(r.json()['id'], int)
        self.assertNotIn(PASSWORD, r.text)
        self.assertError(self.signup(name)[1], 409, 'conflict')
        c = Client(self.app.url)
        self.assertError(c.request('POST', '/users', json_body={'username': 'Al', 'password': PASSWORD}), 422, 'validation_error', ['username'])
        self.assertError(c.request('POST', '/users', json_body={'username': uniq('u'), 'password': 'short'}), 422, 'validation_error', ['password'])
        self.assertError(c.request('POST', '/users', json_body={'username': 'a b', 'password': 1}), 422, 'validation_error', ['username', 'password'])
        t = self.login(name)
        self.assertEqual(t.status, 201, t.text)
        self.assertTrue(isinstance(t.json()['token'], str) and t.json()['token'])
        self.assertError(self.login(name, 'wrong password'), 401, 'unauthorized')
        self.assertError(self.login(uniq('ghost')), 401, 'unauthorized')

    def test_m3_token_required(self):
        a = self.user()
        b = self.create(a, url='https://secret.example.com')
        for token in (None, 'nonsense'):
            anon = Api(self.app.url, token)
            for r in (anon.post('/bookmarks', {'url': 'https://e.com'}), anon.list(), anon.get(f"/bookmarks/{b['id']}"),
                      anon.get('/bookmarks/987654'), anon.put('/bookmarks/987654', {'url': 'bad'}),
                      anon.delete(f"/bookmarks/{b['id']}"), anon.post('/import', [{'url': 'https://e.com'}]),
                      anon.post('/bookmarks', {'url': 'bad'})):
                self.assertError(r, 401, 'unauthorized')
        basic = Api(self.app.url)
        self.assertError(basic.get('/bookmarks', headers={'Authorization': f'Basic {a.token}'}), 401, 'unauthorized')
        self.assertEqual(a.get(f"/bookmarks/{b['id']}").status, 200, 'nothing was deleted')

    def test_m3_users_see_only_their_own(self):
        a, b = self.user(), self.user()
        w = uniq('own')
        mine = self.create(a, url=f'https://a.example.com/{w}', title='A private', tags=['shared'])
        theirs = self.create(b, url=f'https://b.example.com/{w}', title='B private', tags=['shared'])
        self.assertGreater(theirs['id'], mine['id'], 'ids are global')
        for r in (b.get(f"/bookmarks/{mine['id']}"), b.put(f"/bookmarks/{mine['id']}", {'url': 'https://hijack.com'}),
                  b.delete(f"/bookmarks/{mine['id']}")):
            self.assertError(r, 404, 'not_found')
        self.assertEqual([i['id'] for i in b.list().json()['items']], [theirs['id']])
        self.assertEqual([i['id'] for i in b.list(q=w).json()['items']], [theirs['id']])
        self.assertEqual([i['id'] for i in a.list(tag='shared').json()['items']], [mine['id']])
        self.assertEqual(a.get(f"/bookmarks/{mine['id']}").json()['url'], f'https://a.example.com/{w}')

    def test_m3_logout_and_several_tokens(self):
        a = self.user()
        t2 = self.login(a.name).json()['token']
        self.assertNotEqual(t2, a.token)
        b = self.create(a, url='https://two.example.com')
        a2 = Api(self.app.url, t2)
        self.assertEqual(a2.get(f"/bookmarks/{b['id']}").status, 200)
        r = a.delete('/tokens/current')
        self.assertEqual(r.status, 204, r.text)
        self.assertError(a.list(), 401, 'unauthorized')
        self.assertError(a.delete('/tokens/current'), 401, 'unauthorized')
        self.assertEqual([i['id'] for i in a2.list().json()['items']], [b['id']])

    def test_m3_survives_restart(self):
        a = self.user()
        b = self.create(a, url='https://persist.example.com')
        self.restart()
        r = a.get(f"/bookmarks/{b['id']}")
        self.assertEqual(r.status, 200, f'the token works after a restart: {r.text}')
        self.assertEqual(self.login(a.name).status, 201)
        self.assertError(self.signup(a.name)[1], 409, 'conflict')


class M4EtagImport(ApiTest):
    def test_m4_etag(self):
        api = self.maybe_user()
        r = api.post('/bookmarks', {'url': 'https://etag.example.com'})
        e0 = header(r, 'ETag')
        self.assertTrue(e0 and e0.startswith('"') and e0.endswith('"'), f'a quoted ETag on POST: {e0!r}')
        bid = r.json()['id']
        g1, g2 = api.get(f'/bookmarks/{bid}'), api.get(f'/bookmarks/{bid}')
        self.assertEqual(header(g1, 'ETag'), e0)
        self.assertEqual(header(g2, 'ETag'), e0)
        p = api.put(f'/bookmarks/{bid}', {'url': 'https://etag.example.com', 'title': 'changed'})
        self.assertEqual(p.status, 200, p.text)
        e1 = header(p, 'ETag')
        self.assertTrue(e1 and e1 != e0, f'a new ETag after PUT: {e1!r}')
        self.assertEqual(header(api.get(f'/bookmarks/{bid}'), 'ETag'), e1)

    def test_m4_if_match(self):
        api = self.maybe_user()
        r = api.post('/bookmarks', {'url': 'https://im.example.com', 'title': 'v1'})
        bid, e1 = r.json()['id'], header(r, 'ETag')
        r = api.put(f'/bookmarks/{bid}', {'url': 'https://im.example.com', 'title': 'v2'}, headers={'If-Match': e1})
        self.assertEqual(r.status, 200, r.text)
        e2 = header(r, 'ETag')
        self.assertError(api.put(f'/bookmarks/{bid}', {'url': 'https://im.example.com', 'title': 'lost'}, headers={'If-Match': e1}),
                         412, 'precondition_failed')
        self.assertEqual(api.get(f'/bookmarks/{bid}').json()['title'], 'v2')
        self.assertError(api.delete(f'/bookmarks/{bid}', headers={'If-Match': e1}), 412, 'precondition_failed')
        self.assertEqual(api.get(f'/bookmarks/{bid}').status, 200)
        self.assertError(api.put('/bookmarks/987654', {'url': 'https://e.com'}, headers={'If-Match': e1}), 404, 'not_found')
        self.assertError(api.put(f'/bookmarks/{bid}', {'url': 'bad'}, headers={'If-Match': e1}), 412, 'precondition_failed')
        self.assertEqual(api.delete(f'/bookmarks/{bid}', headers={'If-Match': e2}).status, 204)

    def test_m4_import(self):
        api = self.maybe_user()
        w = uniq('imp')
        items = [{'url': f'https://i.example.com/{w}/1', 'title': 'One', 'tags': ['Read']},
                 {'url': f'https://i.example.com/{w}/2'},
                 {'url': f'https://i.example.com/{w}/3', 'title': 'Three'}]
        r = api.post('/import', items)
        self.assertEqual(r.status, 201, r.text)
        out = r.json()
        self.assertEqual(out['imported'], 3)
        self.assertEqual([(i['url'], i['title'], i['tags']) for i in out['items']],
                         [(items[0]['url'], 'One', ['read']), (items[1]['url'], items[1]['url'], []), (items[2]['url'], 'Three', [])])
        ids = [i['id'] for i in out['items']]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual([i['id'] for i in api.list(q=w).json()['items']], ids[::-1])
        self.assertEqual(api.get(f'/bookmarks/{ids[0]}').json()['title'], 'One')

    def test_m4_import_all_or_nothing(self):
        api = self.maybe_user()
        w = uniq('bad')
        items = [{'url': f'https://i.example.com/{w}/ok'}, {'url': 'not a url'}, {'url': f'https://i.example.com/{w}/ok2'},
                 {'url': f'https://i.example.com/{w}/x', 'title': 'x' * 201, 'tags': ['no spaces allowed']}, 'oops']
        r = api.post('/import', items)
        e = self.assertError(r, 422, 'validation_error')
        got = e.get('items') or []
        self.assertEqual([i.get('index') for i in got], [1, 3, 4], f'error.items: {got}')
        self.assertEqual([set(i.get('fields') or {}) for i in got[:2]], [{'url'}, {'title', 'tags'}])
        self.assertTrue(got[2].get('fields'), 'a non-object item has fields too')
        self.assertEqual(api.list(q=w).json()['items'], [], 'nothing is imported')

    def test_m4_import_body(self):
        api = self.maybe_user()
        for bad in ({'url': 'https://e.com'}, [], [{'url': f'https://e.com/{i}'} for i in range(501)]):
            self.assertError(api.post('/import', bad), 422, 'validation_error', ['body'])
        self.assertError(api.call('POST', '/import', raw='[{"url": '), 400, 'bad_request')


class M5RateLimit(ApiTest):
    ENV = {'RATE_LIMIT_WRITES': 5, 'RATE_LIMIT_WINDOW': 3}

    def exhaust(self, api, tag):
        for i in range(5):
            self.create(api, url=f'https://r.example.com/{i}', tags=[tag])

    def test_m5_limit(self):
        api = self.user()
        tag = uniq('rl')
        self.exhaust(api, tag)
        r = api.post('/bookmarks', {'url': 'https://r.example.com/6', 'tags': [tag]})
        self.assertError(r, 429, 'rate_limited')
        ra = header(r, 'Retry-After')
        self.assertTrue(ra and ra.strip().isdigit() and 1 <= int(ra) <= 3, f'Retry-After: whole seconds 1-3, got {ra!r}')
        self.assertError(api.delete(f"/bookmarks/{api.list(tag=tag).json()['items'][0]['id']}"), 429, 'rate_limited')
        for _ in range(10):
            self.assertEqual(api.list(tag=tag).status, 200, 'reads are not limited')
        self.assertEqual(len(api.list(tag=tag).json()['items']), 5, 'a refused write changes nothing')

    def test_m5_per_token(self):
        api = self.user()
        self.exhaust(api, uniq('pt'))
        self.assertEqual(api.post('/bookmarks', {'url': 'https://r.example.com'}).status, 429)
        same_user = Api(self.app.url, self.login(api.name).json()['token'])
        self.assertEqual(same_user.post('/bookmarks', {'url': 'https://r.example.com/t2'}).status, 201)
        other = self.user()
        self.assertEqual(other.post('/bookmarks', {'url': 'https://r.example.com/u2'}).status, 201)

    def test_m5_failed_writes_count(self):
        api = self.user()
        for _ in range(3):
            self.assertError(api.put('/bookmarks/987654', {'url': 'https://e.com'}), 404, 'not_found')
        self.assertError(api.post('/bookmarks', {'url': 'bad'}), 422, 'validation_error')
        self.assertEqual(api.post('/import', [{'url': 'https://r.example.com/a'}, {'url': 'https://r.example.com/b'}]).status, 201)
        self.assertError(api.post('/bookmarks', {'url': 'https://r.example.com/c'}), 429, 'rate_limited')

    def test_m5_window_slides(self):
        api = self.user()
        self.exhaust(api, uniq('ws'))
        r = api.post('/bookmarks', {'url': 'https://r.example.com/w'})
        self.assertEqual(r.status, 429, r.text)
        time.sleep(int(header(r, 'Retry-After') or 3) + 0.3)
        self.assertEqual(api.post('/bookmarks', {'url': 'https://r.example.com/w'}).status, 201, 'allowed again after Retry-After')

    def test_m5_unknown_token_is_401(self):
        anon = Api(self.app.url, 'not-a-token')
        for _ in range(7):
            self.assertError(anon.post('/bookmarks', {'url': 'https://e.com'}), 401, 'unauthorized')
