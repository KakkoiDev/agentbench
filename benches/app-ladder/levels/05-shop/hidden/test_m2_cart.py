from ladder_test import *
from shop_helpers import *


class Cart(AppTest):
    def test_m2_add_lines_and_totals(self):
        c = self.client()
        r = add(c, 'house-blend', 2)
        self.assertEqual(r.status, 200)
        self.assertTrue(r.url.endswith('/cart'), r.url)
        add(c, 'earl-grey', 3)
        r = c.get('/cart')
        self.assertEqual(cart(c), [('house-blend', 2), ('earl-grey', 3)])
        self.assertEqual(inner(r.text, 'cart-item', 'data-slug', 'house-blend', 'item-name'), 'House Blend Coffee')
        self.assertEqual(inner(r.text, 'cart-item', 'data-slug', 'house-blend', 'item-price'), '$12.99')
        self.assertEqual(inner(r.text, 'cart-item', 'data-slug', 'house-blend', 'item-total'), '$25.98')
        self.assertEqual(inner(r.text, 'cart-item', 'data-slug', 'earl-grey', 'item-total'), '$22.50')
        self.assertEqual(text(r, 'cart-subtotal'), '$48.48')
        self.assertEqual(text(r, 'cart-count'), '5')
        add(c, 'house-blend')   # quantity defaults to 1, adds to the existing line
        r = c.get('/cart')
        self.assertEqual(cart(c), [('house-blend', 3), ('earl-grey', 3)])
        self.assertEqual(text(r, 'cart-subtotal'), '$61.47')
        self.assertEqual(text(c.get('/'), 'cart-count'), '6')

    def test_m2_update_and_remove(self):
        c = self.client()
        add(c, 'sencha-green')
        add(c, 'stoneware-mug', 2)
        r = c.post('/cart/update', {'slug': 'sencha-green', 'quantity': '4'})
        self.assertEqual(r.status, 200)
        self.assertEqual(cart(c), [('sencha-green', 4), ('stoneware-mug', 2)])
        r = c.get('/cart')
        self.assertEqual(inner(r.text, 'cart-item', 'data-slug', 'sencha-green', 'item-total'), '$35.96')
        self.assertEqual(text(r, 'cart-subtotal'), '$71.96')
        c.post('/cart/update', {'slug': 'stoneware-mug', 'quantity': '0'})
        self.assertEqual(cart(c), [('sencha-green', 4)])
        c.post('/cart/remove', {'slug': 'sencha-green'})
        r = c.get('/cart')
        self.assertEqual(cart(c), [])
        self.assertTrue(find(r.text, 'cart-empty'))
        self.assertEqual(text(r, 'cart-count'), '0')

    def test_m2_each_visitor_has_a_cart(self):
        a, b = self.client(), self.client()
        add(a, 'jasmine-pearls', 2)
        self.assertEqual(cart(a), [('jasmine-pearls', 2)])
        r = b.get('/cart')
        self.assertEqual(cart(b), [])
        self.assertTrue(find(r.text, 'cart-empty'))
        self.assertEqual(text(r, 'cart-count'), '0')
        add(b, 'french-press')
        self.assertEqual(cart(a), [('jasmine-pearls', 2)])
        self.assertEqual(cart(b), [('french-press', 1)])

    def test_m2_stock_and_quantity_limits(self):
        c = self.client()
        add(c, 'decaf-swiss-water', 2)
        r = add(c, 'decaf-swiss-water', 2)
        self.assertEqual(r.status, 400)
        self.assertEqual(text(r, 'error'), 'Only 3 left in stock')
        self.assertEqual(cart(c), [('decaf-swiss-water', 2)])
        r = c.post('/cart/update', {'slug': 'decaf-swiss-water', 'quantity': '4'})
        self.assertEqual(r.status, 400)
        self.assertEqual(text(r, 'error'), 'Only 3 left in stock')
        self.assertEqual(cart(c), [('decaf-swiss-water', 2)])
        self.assertEqual(add(c, 'decaf-swiss-water', 1).status, 200)
        self.assertEqual(cart(c), [('decaf-swiss-water', 3)])
        r = add(c, 'espresso-roast')
        self.assertEqual(r.status, 400)
        self.assertEqual(text(r, 'error'), 'Only 0 left in stock')
        for bad in ('0', '-2', 'two', '1.5'):
            r = add(c, 'earl-grey', bad)
            self.assertEqual(r.status, 400, bad)
            self.assertEqual(text(r, 'error'), 'Quantity must be a whole number, 1 or more')
        self.assertEqual(add(c, 'no-such-product').status, 404)
        self.assertEqual(cart(c), [('decaf-swiss-water', 3)])

    def test_m2_money_format_with_thousands(self):
        c = self.client()
        add(c, 'paper-filters', 200)
        r = c.get('/cart')
        self.assertEqual(inner(r.text, 'cart-item', 'data-slug', 'paper-filters', 'item-total'), '$1,198.00')
        self.assertEqual(text(r, 'cart-subtotal'), '$1,198.00')

    def test_m2_browser_add_update_remove(self):
        with browser() as b:
            page = b.new_page()
            page.goto(self.app.url + '/product/earl-grey')
            page.fill('input[name=quantity]', '2')
            page.click('[data-testid=add-to-cart]')
            page.wait_for_selector('[data-testid=cart-item][data-slug=earl-grey]', timeout=10000)
            row = '[data-testid=cart-item][data-slug=earl-grey]'
            self.assertEqual(page.inner_text(f'{row} [data-testid=item-total]').strip(), '$15.00')
            page.fill(f'{row} input[name=quantity]', '5')
            page.click(f'{row} [data-testid=update-item]')
            page.wait_for_function(
                "document.querySelector('[data-testid=cart-subtotal]') && "
                "document.querySelector('[data-testid=cart-subtotal]').innerText.trim() === '$37.50'", timeout=10000)
            page.click(f'{row} [data-testid=remove-item]')
            page.wait_for_selector('[data-testid=cart-empty]', timeout=10000)
