"""Pure pricing, cart and validation rules. Money is integer cents."""
import re
from datetime import date

FREE_SHIPPING_FROM = 5000
SHIPPING = 500
TAX_PERCENT = 10

SLUG_RE = re.compile(r'^[a-z0-9]+(-[a-z0-9]+)*$')
EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
AMOUNT_RE = re.compile(r'^\d+(\.\d{1,2})?$')
INT_RE = re.compile(r'^\d+$')
CODE_RE = re.compile(r'^[A-Za-z0-9]{3,20}$')
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def money(cents):
    sign = '-' if cents < 0 else ''
    cents = abs(cents)
    return f'{sign}${cents // 100:,}.{cents % 100:02d}'


def dollars(cents):
    return f'{cents // 100}.{cents % 100:02d}'


def half_up_percent(amount, percent):
    """amount x percent / 100, rounded half up to the cent (amount >= 0)."""
    return (amount * percent * 2 + 100) // 200


def parse_amount(text):
    """'12', '12.5', '12.50' -> cents; None when invalid or not more than 0."""
    text = (text or '').strip()
    if not AMOUNT_RE.match(text):
        return None
    whole, _, frac = text.partition('.')
    cents = int(whole) * 100 + int((frac + '00')[:2])
    return cents if cents > 0 else None


def parse_int(text, minimum):
    text = (text or '').strip()
    if not INT_RE.match(text):
        return None
    v = int(text)
    return v if v >= minimum else None


def valid_email(text):
    return bool(EMAIL_RE.match(text or ''))


def stock_label(stock):
    if stock <= 0:
        return 'Out of stock'
    if stock <= 5:
        return f'Only {stock} left'
    return 'In stock'


def line_totals(lines):
    """lines: [{price_cents, quantity, ...}] -> same dicts with total_cents."""
    return [dict(l, total_cents=l['price_cents'] * l['quantity']) for l in lines]


def discount_amount(discount, subtotal):
    if not discount:
        return 0
    if discount['kind'] == 'percent':
        return half_up_percent(subtotal, discount['value'])
    return min(discount['value'], subtotal)


def totals(lines, discount=None):
    subtotal = sum(l['price_cents'] * l['quantity'] for l in lines)
    off = discount_amount(discount, subtotal)
    taxable = subtotal - off
    shipping = 0 if taxable >= FREE_SHIPPING_FROM else SHIPPING
    tax = half_up_percent(taxable, TAX_PERCENT)
    return dict(subtotal=subtotal, discount=off, shipping=shipping, tax=tax, total=taxable + shipping + tax)


def merge_quantities(account_lines, guest_lines, stock):
    """[(slug, qty)] + [(slug, qty)] -> [(slug, qty)], quantities added and capped at stock[slug]."""
    out = dict(account_lines)
    order = [s for s, _ in account_lines]
    for slug, q in guest_lines:
        if slug not in out:
            order.append(slug)
        out[slug] = min(out.get(slug, 0) + q, stock.get(slug, 0))
    return [(s, out[s]) for s in order if out[s] > 0]


def code_problem(discount, today, uses, used_by_me, logged_in):
    """The error message for applying a code, or None when it can be used."""
    if not logged_in:
        return 'Log in to use a discount code'
    if not discount:
        return 'Unknown discount code'
    if discount['expires'] and today > date.fromisoformat(discount['expires']):
        return 'This code has expired'
    if discount['max_uses'] is not None and uses >= discount['max_uses']:
        return 'This code has been used up'
    if used_by_me:
        return 'You have already used this code'
    return None


def product_errors(form, categories, slug_taken=None):
    """Validate an admin product form. Returns (values, errors)."""
    errors, v = {}, {}
    if slug_taken is not None:
        slug = (form.get('slug') or '').strip()
        v['slug'] = slug
        if not SLUG_RE.match(slug):
            errors['slug'] = 'Slug must be lowercase letters, digits and dashes'
        elif slug_taken(slug):
            errors['slug'] = 'Slug is already taken'
    v['name'] = (form.get('name') or '').strip()
    if not v['name']:
        errors['name'] = 'Name is required'
    v['category'] = (form.get('category') or '').strip()
    if v['category'] not in categories:
        errors['category'] = 'Choose a category'
    v['price'] = (form.get('price') or '').strip()
    v['price_cents'] = parse_amount(v['price'])
    if v['price_cents'] is None:
        errors['price'] = 'Price must be a positive amount like 12.50'
    v['stock'] = (form.get('stock') or '').strip()
    v['stock_n'] = parse_int(v['stock'], 0)
    if v['stock_n'] is None:
        errors['stock'] = 'Stock must be a whole number, 0 or more'
    v['description'] = (form.get('description') or '').strip()
    return v, errors


def discount_errors(form, code_taken):
    errors, v = {}, {k: (form.get(k) or '').strip() for k in ('code', 'kind', 'value', 'expires', 'max_uses')}
    if not CODE_RE.match(v['code']):
        errors['code'] = 'Code must be 3 to 20 letters or digits'
    elif code_taken(v['code'].upper()):
        errors['code'] = 'Code already exists'
    if v['kind'] not in ('percent', 'fixed'):
        errors['kind'] = 'Choose percent or fixed'
    elif v['kind'] == 'percent':
        n = parse_int(v['value'], 1)
        if n is None or n > 100:
            errors['value'] = 'Percent must be a whole number from 1 to 100'
        v['value_n'] = n
    else:
        v['value_n'] = parse_amount(v['value'])
        if v['value_n'] is None:
            errors['value'] = 'Amount must be a positive amount like 5.00'
    if v['expires']:
        ok = bool(DATE_RE.match(v['expires']))
        if ok:
            try:
                date.fromisoformat(v['expires'])
            except ValueError:
                ok = False
        if not ok:
            errors['expires'] = 'Use the date format YYYY-MM-DD'
    v['max_uses_n'] = None
    if v['max_uses']:
        v['max_uses_n'] = parse_int(v['max_uses'], 1)
        if v['max_uses_n'] is None:
            errors['max_uses'] = 'Max uses must be a whole number, 1 or more'
    return v, errors
