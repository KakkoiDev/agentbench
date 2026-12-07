import os
from pathlib import Path

from ladder_test import *
from shop_helpers import *


class Accounts(AppTest):
    def test_m4_signup_login_logout(self):
        c = self.client()
        r = signup(c, 'Bea@Example.com', 'correct-horse')
        self.assertEqual(r.status, 200)
        self.assertTrue(r.url.rstrip('/') == self.app.url, r.url)
        self.assertEqual(text(r, 'account-email'), 'bea@example.com')
        self.assertFalse(find(r.text, 'login-link'))
        r = c.post('/logout')
        self.assertEqual(r.status, 200)
        self.assertIsNone(text(r, 'account-email'))
        self.assertTrue(find(r.text, 'login-link'))
        for email, pw in (('bea@example.com', 'wrong-horse'), ('nobody@example.com', 'correct-horse')):
            r = login(c, email, pw)
            self.assertEqual(r.status, 400)
            self.assertEqual(text(r, 'error'), 'Invalid email or password')
            self.assertIsNone(text(r, 'account-email'))
        r = login(c, 'BEA@example.com', 'correct-horse')
        self.assertEqual(r.status, 200)
        self.assertEqual(text(r, 'account-email'), 'bea@example.com')
        self.assertEqual(text(c.get('/cart'), 'account-email'), 'bea@example.com')

    def test_m4_signup_validation(self):
        c = self.client()
        signup(c, 'taken@example.com')
        c = self.client()
        r = signup(c, 'not-an-email', 'short')
        self.assertEqual(r.status, 400)
        self.assertEqual(text(r, 'error-email'), 'Enter a valid email address')
        self.assertEqual(text(r, 'error-password'), 'Password must be at least 8 characters')
        r = signup(c, 'TAKEN@example.com', 'long-enough-pw')
        self.assertEqual(r.status, 400)
        self.assertEqual(text(r, 'error-email'), 'An account with this email already exists')
        self.assertIsNone(text(r, 'error-password'))
        r = signup(c, 'fresh@example.com', '1234567')
        self.assertEqual(r.status, 400)
        self.assertIsNone(text(r, 'error-email'))
        self.assertEqual(field_values(r.text).get('email'), 'fresh@example.com')
        self.assertIsNone(text(r, 'account-email'))
        self.assertEqual(signup(c, 'fresh@example.com', '12345678').status, 200)

    def test_m4_passwords_are_not_stored_in_plain_text(self):
        c = self.client()
        secret = 'Zebra-Quartz-9931'
        self.assertEqual(signup(c, 'hash@example.com', secret).status, 200)
        c.post('/logout')
        self.assertEqual(text(login(c, 'hash@example.com', secret), 'account-email'), 'hash@example.com')
        files = [p for p in Path(self.app.data_dir).rglob('*') if p.is_file()]
        self.assertTrue(files, 'nothing stored under DATA_DIR')
        for p in files:
            blob = p.read_bytes()
            for pw in (secret, ADMIN[1]):
                self.assertNotIn(pw.encode(), blob, f'{pw} in plain text in {p.name}')
                self.assertNotIn(pw.encode('utf-16-le'), blob, p.name)

    def test_m4_my_orders_only(self):
        guest = self.client()
        r = guest.get('/orders', follow=False)
        self.assertEqual(r.status, 303)
        self.assertTrue(location(r).endswith('/login'), r.headers)
        add(guest, 'earl-grey')
        guest_order = order_number(place_order(guest))
        a, b = self.client(), self.client()
        signup(a, 'ann@example.com')
        signup(b, 'ben@example.com')
        self.assertTrue(find(b.get('/orders').text, 'no-orders'))
        add(a, 'earl-grey')
        a1 = order_number(place_order(a, email='ann@example.com'))
        add(b, 'sencha-green')
        b1 = order_number(place_order(b, email='ben@example.com'))
        add(b, 'sencha-green', 2)
        b2 = order_number(place_order(b, email='ben@example.com'))
        self.assertTrue(all((guest_order, a1, b1, b2)))
        r = a.get('/orders')
        self.assertEqual([e['attrs'].get('data-number') for e in find(r.text, 'order-row')], [a1])
        self.assertIn(f'/orders/{a1}', r.text)
        r = b.get('/orders')
        self.assertEqual([e['attrs'].get('data-number') for e in find(r.text, 'order-row')], [b2, b1])
        self.assertEqual(inner(r.text, 'order-row', 'data-number', b2, 'order-total'), '$24.78')
        self.assertEqual(inner(r.text, 'order-row', 'data-number', b2, 'order-status'), 'paid')
        self.assertEqual(a.get(f'/orders/{b1}').status, 404)
        self.assertEqual(a.get(f'/orders/{guest_order}').status, 404)
        self.assertEqual(b.get(f'/orders/{b1}').status, 200)
        b2c = self.client()
        login(b2c, 'ben@example.com', 'correct-horse-1')
        self.assertEqual(b2c.get(f'/orders/{b1}').status, 200)   # the account's order, from another browser

    def test_m4_guest_cart_carries_into_account(self):
        c = self.client()
        signup(c, 'cat@example.com')
        add(c, 'stoneware-mug')
        add(c, 'latte-bowl', 4)
        c.post('/logout')
        self.assertEqual(cart(c), [])
        self.assertEqual(text(c.get('/cart'), 'cart-count'), '0')
        add(c, 'stoneware-mug', 2)
        add(c, 'travel-tumbler')
        add(c, 'latte-bowl', 4)   # 4 + 4 is more than the 6 in stock: capped
        r = login(c, 'cat@example.com', 'correct-horse-1')
        self.assertEqual(text(r, 'cart-count'), '10')
        self.assertEqual(sorted(cart(c)), [('latte-bowl', 6), ('stoneware-mug', 3), ('travel-tumbler', 1)])
        other = self.client()
        login(other, 'cat@example.com', 'correct-horse-1')
        self.assertEqual(sorted(cart(other)), [('latte-bowl', 6), ('stoneware-mug', 3), ('travel-tumbler', 1)])

    def test_m4_checkout_as_account(self):
        c = self.client()
        signup(c, 'dan@example.com')
        add(c, 'ethiopia-yirgacheffe')
        r = c.get('/checkout')
        self.assertEqual(field_values(r.text).get('email'), 'dan@example.com')
        number = order_number(place_order(c, email='dan@example.com'))
        self.assertIsNotNone(number)
        c.post('/logout')
        self.assertEqual(c.get(f'/orders/{number}').status, 404)   # a guest again: not the account's browser any more
        login(c, 'dan@example.com', 'correct-horse-1')
        self.assertEqual(c.get(f'/orders/{number}').status, 200)
