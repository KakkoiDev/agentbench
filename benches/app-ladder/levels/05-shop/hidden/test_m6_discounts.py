from ladder_test import *
from shop_helpers import *


def code_form(code, kind='percent', value='10', expires='', max_uses=''):
    return dict(code=code, kind=kind, value=value, expires=expires, max_uses=max_uses)


class Discounts(AppTest):
    _admin = None

    def admin(self):
        if Discounts._admin is None:
            Discounts._admin = admin(self.app.url)
        return Discounts._admin

    def make(self, *a, **k):
        r = self.admin().post('/admin/discounts', code_form(*a, **k))
        self.assertTrue(r.status == 200 and r.url.endswith('/admin/discounts'), (r.status, r.url, text(r, 'error-code')))
        return r

    def user(self, email):
        c = self.client()
        self.assertEqual(signup(c, email).status, 200)
        return c

    def uses(self, code):
        return inner(self.admin().get('/admin/discounts').text, 'admin-discount', 'data-code', code, 'discount-uses')

    def apply(self, c, code):
        return c.post('/cart/code', {'code': code})

    def test_m6_create_codes_and_validation(self):
        a = self.admin()
        cases = [
            (code_form('ab'), 'code', 'Code must be 3 to 20 letters or digits'),
            (code_form('SAVE 10'), 'code', 'Code must be 3 to 20 letters or digits'),
            (code_form('A' * 21), 'code', 'Code must be 3 to 20 letters or digits'),
            (code_form('KINDX', kind='bogus'), 'kind', 'Choose percent or fixed'),
            (code_form('PCTX', value='0'), 'value', 'Percent must be a whole number from 1 to 100'),
            (code_form('PCTX', value='101'), 'value', 'Percent must be a whole number from 1 to 100'),
            (code_form('PCTX', value='12.5'), 'value', 'Percent must be a whole number from 1 to 100'),
            (code_form('FIXX', kind='fixed', value='0'), 'value', 'Amount must be a positive amount like 5.00'),
            (code_form('FIXX', kind='fixed', value='five'), 'value', 'Amount must be a positive amount like 5.00'),
            (code_form('DATEX', expires='2026-13-01'), 'expires', 'Use the date format YYYY-MM-DD'),
            (code_form('DATEX', expires='31/12/2099'), 'expires', 'Use the date format YYYY-MM-DD'),
            (code_form('MAXX', max_uses='0'), 'max_uses', 'Max uses must be a whole number, 1 or more'),
            (code_form('MAXX', max_uses='lots'), 'max_uses', 'Max uses must be a whole number, 1 or more'),
        ]
        for form, field, msg in cases:
            r = a.post('/admin/discounts', form)
            self.assertEqual(r.status, 400, form)
            self.assertEqual(text(r, f'error-{field}'), msg, form)
        r = self.make('save10', expires='2099-12-31', max_uses='5')
        self.assertIn('SAVE10', [e['attrs'].get('data-code') for e in find(r.text, 'admin-discount')])
        self.assertEqual(self.uses('SAVE10'), '0')
        r = a.post('/admin/discounts', code_form('Save10', kind='fixed', value='5'))
        self.assertEqual(r.status, 400)
        self.assertEqual(text(r, 'error-code'), 'Code already exists')
        codes = [e['attrs'].get('data-code') for e in find(a.get('/admin/discounts').text, 'admin-discount')]
        self.assertFalse({'AB', 'KINDX', 'PCTX', 'FIXX', 'DATEX', 'MAXX'} & set(codes), codes)
        u = self.user('mallory@example.com')
        self.assertEqual(u.get('/admin/discounts').status, 403)
        self.assertEqual(u.post('/admin/discounts', code_form('HACKED')).status, 403)
        self.assertEqual(self.client().post('/admin/discounts', code_form('HACKED2')).status, 403)

    def test_m6_percent_code_exact_totals(self):
        self.make('PCT15', value='15')
        c = self.user('pat@example.com')
        add(c, 'earl-grey')
        add(c, 'rooibos-vanilla')
        r = self.apply(c, 'pct15')
        self.assertEqual(r.status, 200)
        self.assertTrue(r.url.endswith('/checkout'), r.url)
        self.assertEqual(text(r, 'applied-code'), 'PCT15')
        self.assertEqual(summary(r), dict(subtotal=1445, discount=217, shipping=500, tax=123, total=1851))
        self.assertEqual(text(c.get('/cart'), 'cart-subtotal'), '$14.45')
        r = place_order(c, email='pat@example.com')
        self.assertIsNotNone(order_number(r))
        self.assertEqual(summary(r, 'order'), dict(subtotal=1445, discount=217, shipping=500, tax=123, total=1851))
        self.assertEqual(text(r, 'order-discount'), '$2.17')
        self.assertEqual(self.uses('PCT15'), '1')
        add(c, 'earl-grey')
        r = c.get('/checkout')
        self.assertIsNone(text(r, 'applied-code'))
        self.assertEqual(summary(r)['discount'], 0)

    def test_m6_fixed_codes_and_free_shipping_line(self):
        self.make('FIX450', kind='fixed', value='4.5')
        self.make('FIX451', kind='fixed', value='4.51')
        self.make('BIG100', kind='fixed', value='100')
        c = self.user('fay@example.com')
        add(c, 'gooseneck-kettle')
        r = self.apply(c, 'FIX450')
        self.assertEqual(summary(r), dict(subtotal=5450, discount=450, shipping=0, tax=500, total=5500))
        r = self.apply(c, 'fix451')
        self.assertEqual(text(r, 'applied-code'), 'FIX451')
        self.assertEqual(summary(r), dict(subtotal=5450, discount=451, shipping=500, tax=500, total=5999))
        r = self.apply(c, '')
        self.assertTrue(r.url.endswith('/checkout'), r.url)
        self.assertIsNone(text(r, 'applied-code'))
        self.assertEqual(summary(r), dict(subtotal=5450, discount=0, shipping=0, tax=545, total=5995))
        d = self.user('dot@example.com')
        add(d, 'sencha-green')
        r = self.apply(d, 'BIG100')
        self.assertEqual(summary(r), dict(subtotal=899, discount=899, shipping=500, tax=0, total=500))
        r = place_order(d, email='dot@example.com')
        self.assertEqual(text(r, 'order-total'), '$5.00')
        self.assertEqual(text(r, 'order-discount'), '$8.99')

    def test_m6_code_errors(self):
        self.make('OLD5', value='5', expires='2020-01-01')
        self.make('LATER5', value='5', expires='2099-12-31')
        self.make('ONCE5', value='5', max_uses='1')
        self.make('MULTI5', value='5')
        guest = self.client()
        add(guest, 'earl-grey')
        r = self.apply(guest, 'MULTI5')
        self.assertEqual(r.status, 400)
        self.assertEqual(text(r, 'error-code'), 'Log in to use a discount code')
        x = self.user('xavier@example.com')
        add(x, 'earl-grey')
        for code, msg in (('NOPE', 'Unknown discount code'), ('old5', 'This code has expired')):
            r = self.apply(x, code)
            self.assertEqual(r.status, 400, code)
            self.assertEqual(text(r, 'error-code'), msg, code)
            self.assertIsNone(text(r, 'applied-code'))
        self.assertEqual(text(self.apply(x, 'LATER5'), 'applied-code'), 'LATER5')
        self.assertEqual(text(self.apply(x, 'ONCE5'), 'applied-code'), 'ONCE5')
        self.assertIsNotNone(order_number(place_order(x, email='xavier@example.com')))
        y = self.user('yolanda@example.com')
        add(y, 'earl-grey')
        r = self.apply(y, 'once5')
        self.assertEqual(r.status, 400)
        self.assertEqual(text(r, 'error-code'), 'This code has been used up')
        self.assertEqual(text(self.apply(y, 'MULTI5'), 'applied-code'), 'MULTI5')
        self.assertIsNotNone(order_number(place_order(y, email='yolanda@example.com')))
        add(y, 'earl-grey')
        r = self.apply(y, 'MULTI5')
        self.assertEqual(r.status, 400)
        self.assertEqual(text(r, 'error-code'), 'You have already used this code')
        self.assertEqual(self.uses('MULTI5'), '1')
        self.assertEqual(self.uses('ONCE5'), '1')

    def test_m6_code_checked_again_at_checkout(self):
        self.make('LAST1', kind='fixed', value='2', max_uses='1')
        p, q = self.user('paula@example.com'), self.user('quinn@example.com')
        for c in (p, q):
            add(c, 'sencha-green', 2)
            self.assertEqual(text(self.apply(c, 'LAST1'), 'applied-code'), 'LAST1')
        self.assertIsNotNone(order_number(place_order(p, email='paula@example.com')))
        r = place_order(q, email='quinn@example.com')
        self.assertEqual(r.status, 400)
        self.assertEqual(text(r, 'error-code'), 'This code has been used up')
        self.assertIsNone(order_number(r))
        self.assertTrue(find(q.get('/orders').text, 'no-orders'))
        self.assertEqual(cart(q), [('sencha-green', 2)])
        self.assertEqual(self.uses('LAST1'), '1')
