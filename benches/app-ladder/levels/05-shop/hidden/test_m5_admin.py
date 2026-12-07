from ladder_test import *
from shop_helpers import *

NEW = dict(slug='cold-brew-kit', name='Cold Brew Kit', category='brewing', price='32.5', stock='7',
           description='A jar, a filter and a recipe card.')


def admin_slugs(resp):
    return [e['attrs'].get('data-slug') for e in find(resp.text, 'admin-product')]


class Admin(AppTest):
    def test_m5_non_admins_get_403(self):
        guest, user = self.client(), self.client()
        signup(user, 'eve@example.com')
        for c in (guest, user):
            for path in ('/admin/products', '/admin/orders', '/admin/products/earl-grey/edit'):
                self.assertEqual(c.get(path).status, 403, path)
            self.assertEqual(c.post('/admin/products', dict(NEW, slug='sneaky-kit')).status, 403)
            self.assertEqual(c.post('/admin/products/earl-grey/stock', {'stock': '0'}).status, 403)
            self.assertEqual(c.post('/admin/products/earl-grey/delete').status, 403)
        self.assertEqual(guest.get('/product/sneaky-kit').status, 404)
        self.assertEqual(text(guest.get('/product/earl-grey'), 'product-stock'), 'In stock')
        r = admin(self.app.url).get('/admin/products')
        self.assertEqual(r.status, 200)
        self.assertIn('earl-grey', admin_slugs(r))

    def test_m5_create_product(self):
        a = admin(self.app.url)
        r = a.post('/admin/products', NEW)
        self.assertEqual(r.status, 200)
        self.assertTrue(r.url.endswith('/admin/products'), r.url)
        self.assertIn('cold-brew-kit', admin_slugs(r))
        self.assertEqual(inner(r.text, 'admin-product', 'data-slug', 'cold-brew-kit', 'admin-stock'), '7')
        guest = self.client()
        p = guest.get('/product/cold-brew-kit')
        self.assertEqual(p.status, 200)
        self.assertEqual(text(p, 'product-name'), 'Cold Brew Kit')
        self.assertEqual(text(p, 'product-price'), '$32.50')
        self.assertEqual(text(p, 'product-stock'), 'In stock')
        brewing = [e['attrs'].get('data-slug') for e in find(guest.get('/?category=brewing').text, 'product')]
        self.assertEqual(brewing, ['pour-over-dripper', 'cold-brew-kit', 'burr-grinder', 'french-press', 'gooseneck-kettle',
                                   'paper-filters'])
        self.assertEqual(add(guest, 'cold-brew-kit', 2).status, 200)
        self.assertEqual(text(guest.get('/cart'), 'cart-subtotal'), '$65.00')

    def test_m5_product_validation(self):
        a = admin(self.app.url)
        r = a.post('/admin/products', dict(slug='Bad Slug', name=' ', category='snacks', price='1.234', stock='-1', description=''))
        self.assertEqual(r.status, 400)
        self.assertEqual(text(r, 'error-slug'), 'Slug must be lowercase letters, digits and dashes')
        self.assertEqual(text(r, 'error-name'), 'Name is required')
        self.assertEqual(text(r, 'error-category'), 'Choose a category')
        self.assertEqual(text(r, 'error-price'), 'Price must be a positive amount like 12.50')
        self.assertEqual(text(r, 'error-stock'), 'Stock must be a whole number, 0 or more')
        r = a.post('/admin/products', dict(NEW, slug='earl-grey'))
        self.assertEqual(r.status, 400)
        self.assertEqual(text(r, 'error-slug'), 'Slug is already taken')
        for f in ('name', 'category', 'price', 'stock'):
            self.assertIsNone(text(r, f'error-{f}'), f)
        self.assertEqual(field_values(r.text).get('name'), 'Cold Brew Kit')
        for slug in ('double--dash', '-lead', 'trail-', 'under_score'):
            self.assertEqual(text(a.post('/admin/products', dict(NEW, slug=slug)), 'error-slug'),
                             'Slug must be lowercase letters, digits and dashes', slug)
        for price in ('0', '0.00', 'abc', '-3', '12.', '$5'):
            r = a.post('/admin/products', dict(NEW, slug='price-test', price=price))
            self.assertEqual(r.status, 400, price)
            self.assertEqual(text(r, 'error-price'), 'Price must be a positive amount like 12.50', price)
        for stock in ('2.5', 'many', ''):
            self.assertEqual(text(a.post('/admin/products', dict(NEW, slug='stock-test', stock=stock)), 'error-stock'),
                             'Stock must be a whole number, 0 or more', stock)
        for slug in ('price-test', 'stock-test', 'double--dash'):
            self.assertEqual(self.client().get(f'/product/{slug}').status, 404)
        r = a.post('/admin/products', dict(NEW, slug='zero-stock-kit', price='0.5', stock='0'))
        self.assertTrue(r.url.endswith('/admin/products'), r.status)
        self.assertEqual(text(self.client().get('/product/zero-stock-kit'), 'product-price'), '$0.50')

    def test_m5_edit_stock_delete(self):
        a = admin(self.app.url)
        r = a.get('/admin/products/earl-grey/edit')
        self.assertEqual(r.status, 200)
        f = field_values(r.text)
        self.assertEqual((f.get('name'), f.get('price'), f.get('stock')), ('Earl Grey', '7.50', '60'))
        self.assertEqual(a.get('/admin/products/nope/edit').status, 404)
        r = a.post('/admin/products/earl-grey', dict(name='Earl Grey Supreme', category='tea', price='8.25', stock='60',
                                                    description='Now with cornflower.'))
        self.assertTrue(r.url.endswith('/admin/products'), r.status)
        p = self.client().get('/product/earl-grey')
        self.assertEqual((text(p, 'product-name'), text(p, 'product-price')), ('Earl Grey Supreme', '$8.25'))
        r = a.post('/admin/products/earl-grey', dict(name='', category='tea', price='8.25', stock='60', description=''))
        self.assertEqual(r.status, 400)
        self.assertEqual(text(r, 'error-name'), 'Name is required')
        r = a.post('/admin/products/french-press/stock', {'stock': '2'})
        self.assertTrue(r.url.endswith('/admin/products'), r.status)
        self.assertEqual(inner(r.text, 'admin-product', 'data-slug', 'french-press', 'admin-stock'), '2')
        self.assertEqual(text(self.client().get('/product/french-press'), 'product-stock'), 'Only 2 left')
        r = a.post('/admin/products/french-press/stock', {'stock': 'lots'})
        self.assertEqual(r.status, 400)
        self.assertEqual(text(r, 'error-stock'), 'Stock must be a whole number, 0 or more')
        shopper = self.client()
        add(shopper, 'paper-filters', 3)
        add(shopper, 'sencha-green')
        r = a.post('/admin/products/paper-filters/delete')
        self.assertTrue(r.url.endswith('/admin/products'), r.status)
        self.assertNotIn('paper-filters', admin_slugs(r))
        self.assertEqual(self.client().get('/product/paper-filters').status, 404)
        self.assertNotIn('data-slug="paper-filters"', self.client().get('/').text)
        self.assertEqual(cart(shopper), [('sencha-green', 1)])
        self.assertEqual(add(shopper, 'paper-filters').status, 404)
        r = a.post('/admin/products', dict(NEW, slug='paper-filters'))
        self.assertEqual(text(r, 'error-slug'), 'Slug is already taken')

    def test_m5_order_status_and_kept_copies(self):
        a = admin(self.app.url)
        buyer = self.client()
        add(buyer, 'gooseneck-kettle', 2)
        n1 = order_number(place_order(buyer))
        add(buyer, 'travel-tumbler', 3)
        n2 = order_number(place_order(buyer))
        r = a.get('/admin/orders')
        self.assertEqual(r.status, 200)
        rows = [e['attrs'].get('data-number') for e in find(r.text, 'admin-order')]
        self.assertEqual(rows[:2], [n2, n1])
        self.assertEqual(inner(r.text, 'admin-order', 'data-number', n1, 'order-status'), 'paid')
        self.assertEqual(inner(r.text, 'admin-order', 'data-number', n1, 'order-total'), '$119.90')
        self.assertIn('ada@example.com', r.text)
        r = a.post(f'/admin/orders/{n1}/status', {'status': 'shipped'})
        self.assertTrue(r.url.endswith('/admin/orders'), r.status)
        self.assertEqual(inner(r.text, 'admin-order', 'data-number', n1, 'order-status'), 'shipped')
        self.assertEqual(text(buyer.get(f'/orders/{n1}'), 'order-status'), 'shipped')
        r = a.post(f'/admin/orders/{n1}/status', {'status': 'cancelled'})
        self.assertEqual(r.status, 400)
        self.assertEqual(text(r, 'error'), 'Cannot change status from shipped to cancelled')
        r = a.post(f'/admin/orders/{n2}/status', {'status': 'refunded'})
        self.assertEqual(r.status, 400)
        self.assertEqual(text(r, 'error'), 'Cannot change status from paid to refunded')
        self.assertEqual(a.post('/admin/orders/SO-99999/status', {'status': 'shipped'}).status, 404)
        self.assertEqual(inner(a.get('/admin/products').text, 'admin-product', 'data-slug', 'travel-tumbler', 'admin-stock'), '15')
        r = a.post(f'/admin/orders/{n2}/status', {'status': 'cancelled'})
        self.assertEqual(inner(r.text, 'admin-order', 'data-number', n2, 'order-status'), 'cancelled')
        self.assertEqual(inner(a.get('/admin/products').text, 'admin-product', 'data-slug', 'travel-tumbler', 'admin-stock'), '18')
        self.assertEqual(inner(a.get('/admin/products').text, 'admin-product', 'data-slug', 'gooseneck-kettle', 'admin-stock'), '5')
        # orders keep their own copy of names and prices
        add(buyer, 'latte-bowl')
        n3 = order_number(place_order(buyer))
        a.post('/admin/products/latte-bowl', dict(name='Giant Bowl', category='mugs', price='99.00', stock='6', description=''))
        self.assertEqual(a.get(f'/orders/{n3}').status, 200)   # admins see every order
        a.post('/admin/products/latte-bowl/delete')
        r = buyer.get(f'/orders/{n3}')
        self.assertEqual(r.status, 200)
        self.assertEqual(inner(r.text, 'order-item', 'data-slug', 'latte-bowl', 'item-name'), 'Latte Bowl')
        self.assertEqual(inner(r.text, 'order-item', 'data-slug', 'latte-bowl', 'item-price'), '$14.25')
        self.assertEqual(text(r, 'order-total'), '$20.68')


class AdminFromEnv(AppTest):
    ENV = {'ADMIN_EMAIL': 'boss@kettle.test', 'ADMIN_PASSWORD': 'boss-secret-77'}

    def test_m5_admin_account_from_env(self):
        c = self.client()
        r = login(c, 'admin@shop.test', 'admin-pass-123')
        self.assertEqual(r.status, 400)
        r = login(c, 'boss@kettle.test', 'boss-secret-77')
        self.assertEqual(text(r, 'account-email'), 'boss@kettle.test')
        self.assertEqual(c.get('/admin/products').status, 200)
        self.assertEqual(c.get('/admin/orders').status, 200)
        self.app.stop()
        self.app.env['ADMIN_PASSWORD'] = 'rotated-secret-88'
        self.app.start()
        c = self.client()
        self.assertEqual(login(c, 'boss@kettle.test', 'boss-secret-77').status, 400)
        self.assertEqual(text(login(c, 'boss@kettle.test', 'rotated-secret-88'), 'account-email'), 'boss@kettle.test')
