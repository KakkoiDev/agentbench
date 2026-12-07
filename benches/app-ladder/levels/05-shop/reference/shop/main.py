"""Kettle & Bean: FastAPI + Jinja2, SQLite under $DATA_DIR, pure rules in pricing.py."""
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import pricing as P
from . import store

HERE = Path(__file__).resolve().parent
app = FastAPI()
app.mount('/static', StaticFiles(directory=HERE / 'static'), name='static')
templates = Jinja2Templates(directory=HERE / 'templates')
templates.env.globals.update(money=P.money, dollars=P.dollars, stock_label=P.stock_label)
db = store.connect()
store.init(db)
LOCK = threading.RLock()
COOKIE = 'kb_session'


# ---------- sessions ----------

@app.middleware('http')
async def session(request: Request, call_next):
    sid = request.cookies.get(COOKIE)
    row = db.execute('SELECT sid, user_id FROM sessions WHERE sid=?', (sid,)).fetchone() if sid else None
    new = row is None
    if new:
        sid = secrets.token_urlsafe(24)
        db.execute('INSERT INTO sessions VALUES (?, NULL)', (sid,))
        user = None
    else:
        user = db.execute('SELECT * FROM users WHERE id=?', (row['user_id'],)).fetchone() if row['user_id'] else None
    request.state.sid, request.state.user = sid, user
    response = await call_next(request)
    sid_now = request.state.sid
    if new or sid_now != sid:
        response.set_cookie(COOKIE, sid_now, httponly=True, samesite='lax', max_age=60 * 60 * 24 * 30)
    return response


def owner(request):
    u = request.state.user
    return f'u:{u["id"]}' if u else f's:{request.state.sid}'


def redirect(url):
    return RedirectResponse(url, status_code=303)


def render(request, name, status=200, **ctx):
    ctx.update(user=request.state.user, cart_count=cart_count(owner(request)))
    return templates.TemplateResponse(request, name, ctx, status_code=status)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    msg = {404: 'Not found', 403: 'Forbidden'}.get(exc.status_code, str(exc.detail))
    return render(request, 'message.html', exc.status_code, title=msg, message=msg)


def require_admin(request):
    u = request.state.user
    if not u or not u['is_admin']:
        raise HTTPException(403)


# ---------- catalog ----------

def categories():
    return db.execute('SELECT * FROM categories ORDER BY pos').fetchall()


def product(slug):
    return db.execute('SELECT * FROM products WHERE slug=? AND deleted=0', (slug,)).fetchone()


def get_product(slug):
    p = product(slug)
    if not p:
        raise HTTPException(404)
    return p


@app.get('/')
def home(request: Request, q: str = '', category: str = ''):
    rows = db.execute('SELECT * FROM products WHERE deleted=0').fetchall()
    needle = q.strip().lower()
    rows = [p for p in rows if (not category or p['category'] == category)
            and (not needle or needle in p['name'].lower() or needle in p['description'].lower())]
    rows.sort(key=lambda p: p['name'].lower())
    return render(request, 'home.html', products=rows, categories=categories(), q=q, category=category)


@app.get('/product/{slug}')
def product_page(request: Request, slug: str):
    return render(request, 'product.html', p=get_product(slug))


# ---------- cart ----------

def cart_lines(own):
    rows = db.execute('SELECT c.slug, c.quantity, p.name, p.price_cents, p.stock FROM cart_items c JOIN products p '
                      'ON p.slug=c.slug AND p.deleted=0 WHERE c.owner=? ORDER BY c.pos', (own,)).fetchall()
    return P.line_totals([dict(r) for r in rows])


def cart_count(own):
    return sum(l['quantity'] for l in cart_lines(own))


def set_qty(own, slug, qty):
    if qty <= 0:
        db.execute('DELETE FROM cart_items WHERE owner=? AND slug=?', (own, slug))
        return
    if db.execute('SELECT 1 FROM cart_items WHERE owner=? AND slug=?', (own, slug)).fetchone():
        db.execute('UPDATE cart_items SET quantity=? WHERE owner=? AND slug=?', (qty, own, slug))
    else:
        pos = db.execute('SELECT COALESCE(MAX(pos),0)+1 FROM cart_items WHERE owner=?', (own,)).fetchone()[0]
        db.execute('INSERT INTO cart_items VALUES (?,?,?,?)', (own, slug, qty, pos))


def in_cart(own, slug):
    r = db.execute('SELECT quantity FROM cart_items WHERE owner=? AND slug=?', (own, slug)).fetchone()
    return r['quantity'] if r else 0


def render_cart(request, status=200, error=None):
    own = owner(request)
    lines = cart_lines(own)
    return render(request, 'cart.html', status, lines=lines, subtotal=sum(l['total_cents'] for l in lines), error=error)


@app.post('/cart/add')
async def cart_add(request: Request):
    form = await request.form()
    p = get_product(form.get('slug', ''))
    raw = (form.get('quantity') or '1').strip() or '1'
    qty = P.parse_int(raw, 1)
    with LOCK:
        own = owner(request)
        error = None
        if qty is None:
            error = 'Quantity must be a whole number, 1 or more'
        elif in_cart(own, p['slug']) + qty > p['stock']:
            error = f'Only {p["stock"]} left in stock'
        if error:
            return render(request, 'product.html', 400, p=p, error=error)
        set_qty(own, p['slug'], in_cart(own, p['slug']) + qty)
    return redirect('/cart')


@app.post('/cart/update')
async def cart_update(request: Request):
    form = await request.form()
    p = get_product(form.get('slug', ''))
    qty = P.parse_int(form.get('quantity'), 0)
    with LOCK:
        own = owner(request)
        if qty is None:
            return render_cart(request, 400, 'Quantity must be a whole number, 1 or more')
        if qty > p['stock']:
            return render_cart(request, 400, f'Only {p["stock"]} left in stock')
        set_qty(own, p['slug'], qty)
    return redirect('/cart')


@app.post('/cart/remove')
async def cart_remove(request: Request):
    form = await request.form()
    with LOCK:
        set_qty(owner(request), form.get('slug', ''), 0)
    return redirect('/cart')


@app.get('/cart')
def cart_page(request: Request):
    return render_cart(request)


# ---------- discounts ----------

def today():
    return datetime.now(timezone.utc).date()


def discount(code):
    return db.execute('SELECT * FROM discounts WHERE code=?', ((code or '').strip().upper(),)).fetchone()


def code_problem(request, code):
    d = discount(code)
    u = request.state.user
    uses = used_by_me = 0
    if d:
        uses = db.execute('SELECT COUNT(*) FROM orders WHERE code=?', (d['code'],)).fetchone()[0]
        if u:
            used_by_me = db.execute('SELECT COUNT(*) FROM orders WHERE code=? AND user_id=?', (d['code'], u['id'])).fetchone()[0]
    return P.code_problem(dict(d) if d else None, today(), uses, used_by_me, bool(u))


def applied(own):
    r = db.execute('SELECT code FROM cart_codes WHERE owner=?', (own,)).fetchone()
    return discount(r['code']) if r else None


@app.post('/cart/code')
async def cart_code(request: Request):
    form = await request.form()
    code = (form.get('code') or '').strip()
    with LOCK:
        own = owner(request)
        if not code:
            db.execute('DELETE FROM cart_codes WHERE owner=?', (own,))
            return redirect('/checkout')
        problem = code_problem(request, code)
        if problem:
            if not cart_lines(own):
                return render(request, 'cart.html', 400, lines=[], subtotal=0, code_error=problem)
            return render_checkout(request, 400, {'code': problem}, {'code': code})
        db.execute('INSERT OR REPLACE INTO cart_codes VALUES (?,?)', (own, code.upper()))
    return redirect('/checkout')


# ---------- checkout ----------

def render_checkout(request, status=200, errors=None, values=None, error=None):
    own = owner(request)
    lines = cart_lines(own)
    d = applied(own)
    values = dict(values or {})
    if 'email' not in values and request.state.user:
        values['email'] = request.state.user['email']
    return render(request, 'checkout.html', status, lines=lines, t=P.totals(lines, dict(d) if d else None),
                  code=d['code'] if d else None, errors=errors or {}, values=values, error=error)


@app.get('/checkout')
def checkout_page(request: Request):
    if not cart_lines(owner(request)):
        return redirect('/cart')
    return render_checkout(request)


@app.post('/checkout')
async def checkout(request: Request):
    form = await request.form()
    values = {k: (form.get(k) or '').strip() for k in ('name', 'email', 'address')}
    with LOCK:
        own = owner(request)
        lines = cart_lines(own)
        if not lines:
            return redirect('/cart')
        errors = {}
        if not values['name']:
            errors['name'] = 'Name is required'
        if not P.valid_email(values['email']):
            errors['email'] = 'Enter a valid email address'
        if not values['address']:
            errors['address'] = 'Address is required'
        if errors:
            return render_checkout(request, 400, errors, values)
        for l in lines:
            if l['quantity'] > l['stock']:
                return render_checkout(request, 409, {}, values, f'{l["name"]}: only {l["stock"]} left in stock')
        d = applied(own)
        if d:
            problem = code_problem(request, d['code'])
            if problem:
                return render_checkout(request, 400, {'code': problem}, values)
        t = P.totals(lines, dict(d) if d else None)
        seq = db.execute('SELECT COALESCE(MAX(seq), 10000) + 1 FROM orders').fetchone()[0]
        number = f'SO-{seq:05d}'
        u = request.state.user
        db.execute('BEGIN')
        db.execute('INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (seq, number, u['id'] if u else None, request.state.sid, values['name'], values['email'], values['address'],
                    t['subtotal'], t['discount'], d['code'] if d else None, t['shipping'], t['tax'], t['total'], 'paid'))
        for i, l in enumerate(lines):
            db.execute('INSERT INTO order_items VALUES (?,?,?,?,?,?)', (number, l['slug'], l['name'], l['price_cents'], l['quantity'], i))
            db.execute('UPDATE products SET stock=stock-? WHERE slug=?', (l['quantity'], l['slug']))
        db.execute('DELETE FROM cart_items WHERE owner=?', (own,))
        db.execute('DELETE FROM cart_codes WHERE owner=?', (own,))
        db.execute('COMMIT')
    return redirect(f'/orders/{number}')


def order_items(number):
    return P.line_totals([dict(r) for r in db.execute('SELECT * FROM order_items WHERE number=? ORDER BY pos', (number,))])


@app.get('/orders/{number}')
def order_page(request: Request, number: str):
    o = db.execute('SELECT * FROM orders WHERE number=?', (number,)).fetchone()
    u = request.state.user
    if not o or not ((u and u['is_admin']) or (o['user_id'] is not None and u and u['id'] == o['user_id'])
                     or (o['user_id'] is None and o['sid'] == request.state.sid)):
        raise HTTPException(404)
    return render(request, 'order.html', o=o, items=order_items(number))


@app.get('/orders')
def orders_page(request: Request):
    u = request.state.user
    if not u:
        return redirect('/login')
    rows = db.execute('SELECT * FROM orders WHERE user_id=? ORDER BY seq DESC', (u['id'],)).fetchall()
    return render(request, 'orders.html', orders=rows)


# ---------- accounts ----------

def log_in(request, user_id):
    """Carry the guest cart into the account and attach the session to it."""
    sid = request.state.sid
    guest = f's:{sid}'
    acct = f'u:{user_id}'
    stock = {r['slug']: r['stock'] for r in db.execute('SELECT slug, stock FROM products WHERE deleted=0')}
    mine = [(l['slug'], l['quantity']) for l in cart_lines(acct)]
    theirs = [(l['slug'], l['quantity']) for l in cart_lines(guest)]
    merged = P.merge_quantities(mine, theirs, stock)
    db.execute('DELETE FROM cart_items WHERE owner IN (?,?)', (acct, guest))
    for i, (slug, q) in enumerate(merged):
        db.execute('INSERT INTO cart_items VALUES (?,?,?,?)', (acct, slug, q, i))
    db.execute('UPDATE sessions SET user_id=? WHERE sid=?', (user_id, sid))


@app.get('/signup')
def signup_page(request: Request):
    return render(request, 'auth.html', mode='signup', errors={}, values={})


@app.post('/signup')
async def signup(request: Request):
    form = await request.form()
    email = (form.get('email') or '').strip().lower()
    password = form.get('password') or ''
    errors = {}
    with LOCK:
        if not P.valid_email(email):
            errors['email'] = 'Enter a valid email address'
        elif db.execute('SELECT 1 FROM users WHERE email=?', (email,)).fetchone():
            errors['email'] = 'An account with this email already exists'
        if len(password) < 8:
            errors['password'] = 'Password must be at least 8 characters'
        if errors:
            return render(request, 'auth.html', 400, mode='signup', errors=errors, values={'email': email})
        uid = db.execute('INSERT INTO users (email, pw) VALUES (?,?)', (email, store.hash_password(password))).lastrowid
        log_in(request, uid)
    return redirect('/')


@app.get('/login')
def login_page(request: Request):
    return render(request, 'auth.html', mode='login', errors={}, values={})


@app.post('/login')
async def login(request: Request):
    form = await request.form()
    email = (form.get('email') or '').strip().lower()
    u = db.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
    if not u or not store.check_password(form.get('password') or '', u['pw']):
        return render(request, 'auth.html', 400, mode='login', errors={}, values={'email': email}, error='Invalid email or password')
    with LOCK:
        log_in(request, u['id'])
    return redirect('/')


@app.post('/logout')
def logout(request: Request):
    db.execute('DELETE FROM sessions WHERE sid=?', (request.state.sid,))
    sid = secrets.token_urlsafe(24)
    db.execute('INSERT INTO sessions VALUES (?, NULL)', (sid,))
    request.state.sid = sid
    return redirect('/')


# ---------- admin: products ----------

def category_slugs():
    return [c['slug'] for c in categories()]


def render_product_form(request, status, p, values, errors):
    return render(request, 'admin_product_form.html', status, p=p, values=values, errors=errors, categories=categories())


@app.get('/admin/products')
def admin_products(request: Request):
    require_admin(request)
    rows = db.execute('SELECT * FROM products WHERE deleted=0 ORDER BY name COLLATE NOCASE').fetchall()
    return render(request, 'admin_products.html', products=rows, categories=categories())


@app.get('/admin/products/new')
def admin_new(request: Request):
    require_admin(request)
    return render_product_form(request, 200, None, {}, {})


@app.post('/admin/products')
async def admin_create(request: Request):
    require_admin(request)
    form = await request.form()
    with LOCK:
        v, errors = P.product_errors(form, category_slugs(),
                                     slug_taken=lambda s: db.execute('SELECT 1 FROM products WHERE slug=?', (s,)).fetchone())
        if errors:
            return render_product_form(request, 400, None, v, errors)
        db.execute('INSERT INTO products (slug,name,category,price_cents,stock,description) VALUES (?,?,?,?,?,?)',
                   (v['slug'], v['name'], v['category'], v['price_cents'], v['stock_n'], v['description']))
    return redirect('/admin/products')


@app.get('/admin/products/{slug}/edit')
def admin_edit(request: Request, slug: str):
    require_admin(request)
    p = get_product(slug)
    values = dict(p, price=P.dollars(p['price_cents']), stock=str(p['stock']))
    return render_product_form(request, 200, p, values, {})


@app.post('/admin/products/{slug}')
async def admin_save(request: Request, slug: str):
    require_admin(request)
    p = get_product(slug)
    form = await request.form()
    with LOCK:
        v, errors = P.product_errors(form, category_slugs())
        if errors:
            return render_product_form(request, 400, p, v, errors)
        db.execute('UPDATE products SET name=?, category=?, price_cents=?, stock=?, description=? WHERE slug=?',
                   (v['name'], v['category'], v['price_cents'], v['stock_n'], v['description'], slug))
    return redirect('/admin/products')


@app.post('/admin/products/{slug}/stock')
async def admin_stock(request: Request, slug: str):
    require_admin(request)
    p = get_product(slug)
    form = await request.form()
    n = P.parse_int(form.get('stock'), 0)
    if n is None:
        rows = db.execute('SELECT * FROM products WHERE deleted=0 ORDER BY name COLLATE NOCASE').fetchall()
        return render(request, 'admin_products.html', 400, products=rows, categories=categories(),
                      stock_error=(slug, 'Stock must be a whole number, 0 or more'))
    db.execute('UPDATE products SET stock=? WHERE slug=?', (n, p['slug']))
    return redirect('/admin/products')


@app.post('/admin/products/{slug}/delete')
def admin_delete(request: Request, slug: str):
    require_admin(request)
    get_product(slug)
    with LOCK:
        db.execute('UPDATE products SET deleted=1 WHERE slug=?', (slug,))
        db.execute('DELETE FROM cart_items WHERE slug=?', (slug,))
    return redirect('/admin/products')


# ---------- admin: orders ----------

def render_admin_orders(request, status=200, error=None):
    rows = db.execute('SELECT * FROM orders ORDER BY seq DESC').fetchall()
    return render(request, 'admin_orders.html', status, orders=rows, error=error)


@app.get('/admin/orders')
def admin_orders(request: Request):
    require_admin(request)
    return render_admin_orders(request)


@app.post('/admin/orders/{number}/status')
async def admin_status(request: Request, number: str):
    require_admin(request)
    form = await request.form()
    new = (form.get('status') or '').strip()
    with LOCK:
        o = db.execute('SELECT * FROM orders WHERE number=?', (number,)).fetchone()
        if not o:
            raise HTTPException(404)
        if (o['status'], new) not in (('paid', 'shipped'), ('paid', 'cancelled')):
            return render_admin_orders(request, 400, f'Cannot change status from {o["status"]} to {new}')
        db.execute('BEGIN')
        db.execute('UPDATE orders SET status=? WHERE number=?', (new, number))
        if new == 'cancelled':
            for it in order_items(number):
                db.execute('UPDATE products SET stock=stock+? WHERE slug=? AND deleted=0', (it['quantity'], it['slug']))
        db.execute('COMMIT')
    return redirect('/admin/orders')


# ---------- admin: discounts ----------

def render_discounts(request, status=200, values=None, errors=None):
    rows = db.execute('SELECT d.*, (SELECT COUNT(*) FROM orders o WHERE o.code=d.code) AS uses FROM discounts d ORDER BY code').fetchall()
    return render(request, 'admin_discounts.html', status, discounts=rows, values=values or {}, errors=errors or {})


@app.get('/admin/discounts')
def admin_discounts(request: Request):
    require_admin(request)
    return render_discounts(request)


@app.post('/admin/discounts')
async def admin_discount_create(request: Request):
    require_admin(request)
    form = await request.form()
    with LOCK:
        v, errors = P.discount_errors(form, lambda c: discount(c))
        if errors:
            return render_discounts(request, 400, v, errors)
        db.execute('INSERT INTO discounts VALUES (?,?,?,?,?)',
                   (v['code'].upper(), v['kind'], v['value_n'], v['expires'] or None, v['max_uses_n']))
    return redirect('/admin/discounts')
