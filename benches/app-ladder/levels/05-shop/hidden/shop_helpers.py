"""Shared helpers for the 05-shop hidden tests."""
import re
from html.parser import HTMLParser

from ladder_test import Client, testids, cents  # noqa: F401

ADMIN = ('admin@shop.test', 'admin-pass-123')
SHIP = dict(name='Ada Lovelace', email='ada@example.com', address='12 Analytical Row, London')


def text(resp, tid):
    """The text of the first element with this data-testid (None when there is none)."""
    found = find(resp.text if hasattr(resp, 'text') else resp, tid)
    return found[0]['text'] if found else None


def by_attr(resp, tid, attr):
    """{attr value: element} for the elements with this data-testid."""
    return {e['attrs'].get(attr): e for e in find(resp.text, tid)}


def inner(html_text, tid, attr, value, child):
    """The text of `child` inside the element data-testid=tid with attr=value."""
    for e in find(html_text, tid):
        if e['attrs'].get(attr) == value:
            f = find(e['html'], child)
            if f:
                return f[0]['text']
    return None


VOID = {'input', 'img', 'br', 'meta', 'link', 'hr', 'source', 'wbr', 'area', 'base', 'col', 'embed', 'param', 'track'}


class _Find(HTMLParser):
    """Like ladder_test.testids, but tolerant of void elements (<input> inside a row) and unclosed children: only the
    root element's own tag name is counted to find where it ends. Also keeps each element's outer HTML."""

    def __init__(self, tid):
        super().__init__(convert_charrefs=True)
        self.tid, self.found, self.stack = tid, [], []   # stack: open matches [tag, depth, text parts, attrs, html parts]

    def _raw(self, s):
        for m in self.stack:
            m[4].append(s)

    def handle_starttag(self, tag, attrs):
        a = {k: (v if v is not None else '') for k, v in attrs}
        raw = self.get_starttag_text()
        for m in self.stack:
            if m[0] == tag:
                m[1] += 1
        self._raw(raw)
        if a.get('data-testid') == self.tid:
            if tag in VOID:
                self.found.append(dict(text=a.get('value', ''), attrs=a, html=raw))
            else:
                self.stack.append([tag, 1, [], a, [raw]])

    def handle_startendtag(self, tag, attrs):
        a = {k: (v if v is not None else '') for k, v in attrs}
        raw = self.get_starttag_text()
        self._raw(raw)
        if a.get('data-testid') == self.tid:
            self.found.append(dict(text=a.get('value', ''), attrs=a, html=raw))

    def handle_endtag(self, tag):
        self._raw(f'</{tag}>')
        for m in list(self.stack):
            if m[0] == tag:
                m[1] -= 1
                if m[1] == 0:
                    self.stack.remove(m)
                    self.found.append(dict(text=' '.join(''.join(m[2]).split()), attrs=m[3], html=''.join(m[4])))

    def handle_data(self, data):
        for m in self.stack:
            m[2].append(data)
        self._raw(data.replace('&', '&amp;').replace('<', '&lt;'))

    def close(self):
        super().close()
        for m in self.stack:   # unclosed at the end of the document
            self.found.append(dict(text=' '.join(''.join(m[2]).split()), attrs=m[3], html=''.join(m[4])))
        self.stack = []


def find(html_text, tid):
    """Every element with data-testid=tid, in document order: [{text, attrs, html}]."""
    p = _Find(tid)
    p.feed(html_text if isinstance(html_text, str) else html_text.text)
    p.close()
    return p.found


class _Inputs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields, self._ta = {}, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'input' and a.get('name') and a.get('name') not in self.fields:
            self.fields[a['name']] = a.get('value') or ''
        if tag == 'textarea' and a.get('name'):
            self._ta = a['name']
            self.fields.setdefault(self._ta, '')

    def handle_endtag(self, tag):
        if tag == 'textarea':
            self._ta = None

    def handle_data(self, data):
        if self._ta:
            self.fields[self._ta] += data


def field_values(html_text):
    """{name: value} for the inputs and textareas of a page (first of each name)."""
    p = _Inputs()
    p.feed(html_text)
    return {k: v.strip() for k, v in p.fields.items()}


def add(c, slug, quantity=1):
    return c.post('/cart/add', {'slug': slug, 'quantity': str(quantity)})


def cart(c):
    """[(slug, quantity)] in cart order."""
    r = c.get('/cart')
    out = []
    for e in find(r.text, 'cart-item'):
        slug = e['attrs'].get('data-slug')
        q = inner(r.text, 'cart-item', 'data-slug', slug, 'item-quantity')
        out.append((slug, int(q) if q and q.strip().isdigit() else q))
    return out


def signup(c, email, password='correct-horse-1'):
    return c.post('/signup', {'email': email, 'password': password})


def login(c, email, password):
    return c.post('/login', {'email': email, 'password': password})


def admin(base):
    c = Client(base)
    r = login(c, *ADMIN)
    assert r.status == 200 and text(r, 'account-email') == ADMIN[0], f'admin login failed: {r.status}'
    return c


def place_order(c, **fields):
    return c.post('/checkout', dict(SHIP, **fields))


ORDER_URL = re.compile(r'/orders/(SO-\d{5})$')


def order_number(resp):
    m = ORDER_URL.search(resp.url)
    return m[1] if m else None


def summary(resp, prefix='summary'):
    return {k: cents(text(resp, f'{prefix}-{k}')) for k in ('subtotal', 'discount', 'shipping', 'tax', 'total')}


def location(resp):
    """The redirect target of a response fetched with follow=False ('' when none)."""
    return next((v for k, v in resp.headers.items() if k.lower() == 'location'), '')
