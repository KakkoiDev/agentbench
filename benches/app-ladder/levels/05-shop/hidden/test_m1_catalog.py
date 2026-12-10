from ladder_test import *
from shop_helpers import *

ALL_BY_NAME = ['pour-over-dripper', 'matcha-ceremonial', 'colombia-supremo', 'burr-grinder', 'decaf-swiss-water',
               'glass-teacup', 'earl-grey', 'espresso-cups', 'espresso-roast', 'ethiopia-yirgacheffe', 'french-press',
               'gooseneck-kettle', 'house-blend', 'travel-tumbler', 'jasmine-pearls', 'latte-bowl', 'paper-filters',
               'rooibos-vanilla', 'sencha-green', 'stoneware-mug']


def slugs(resp):
    return [e['attrs'].get('data-slug') for e in find(resp.text, 'product')]


class Catalog(AppTest):
    def test_m1_home_lists_every_product_by_name(self):
        r = self.client().get('/')
        self.assertEqual(r.status, 200)
        self.assertEqual(slugs(r), ALL_BY_NAME)
        self.assertEqual(inner(r.text, 'product', 'data-slug', 'house-blend', 'product-name'), 'House Blend Coffee')
        self.assertEqual(inner(r.text, 'product', 'data-slug', 'house-blend', 'product-price'), '$12.99')
        self.assertEqual(inner(r.text, 'product', 'data-slug', 'burr-grinder', 'product-price'), '$129.00')
        self.assertIn('/product/earl-grey', r.text)
        self.assertEqual(text(r, 'cart-count'), '0')

    def test_m1_category_filter(self):
        c = self.client()
        r = c.get('/')
        self.assertEqual(len(find(r.text, 'category-link')), 4)
        self.assertEqual(sorted(slugs(c.get('/?category=tea'))),
                         ['earl-grey', 'jasmine-pearls', 'matcha-ceremonial', 'rooibos-vanilla', 'sencha-green'])
        self.assertEqual(slugs(c.get('/?category=mugs')),
                         ['glass-teacup', 'espresso-cups', 'travel-tumbler', 'latte-bowl', 'stoneware-mug'])

    def test_m1_search(self):
        c = self.client()
        self.assertEqual(sorted(slugs(c.get('/?q=MATCHA'))), ['latte-bowl', 'matcha-ceremonial'])
        self.assertEqual(sorted(slugs(c.get('/?q=+green+'))), ['jasmine-pearls', 'sencha-green'])
        self.assertEqual(slugs(c.get('/?q=espresso&category=mugs')), ['espresso-cups'])
        r = c.get('/?q=zebra')
        self.assertEqual(r.status, 200)
        self.assertEqual(slugs(r), [])
        self.assertTrue(find(r.text, 'no-results'))
        self.assertFalse(find(c.get('/?q=tea').text, 'no-results'))

    def test_m1_product_page(self):
        c = self.client()
        r = c.get('/product/house-blend')
        self.assertEqual(r.status, 200)
        self.assertEqual(text(r, 'product-name'), 'House Blend Coffee')
        self.assertEqual(text(r, 'product-price'), '$12.99')
        self.assertEqual(text(r, 'product-stock'), 'In stock')
        self.assertIn('cocoa and toasted nuts', text(r, 'product-description'))
        self.assertTrue(find(r.text, 'add-to-cart'))
        self.assertEqual(text(c.get('/product/decaf-swiss-water'), 'product-stock'), 'Only 3 left')
        self.assertEqual(text(c.get('/product/rooibos-vanilla'), 'product-stock'), 'Only 1 left')
        self.assertEqual(text(c.get('/product/latte-bowl'), 'product-stock'), 'In stock')
        r = c.get('/product/espresso-roast')
        self.assertEqual(text(r, 'product-stock'), 'Out of stock')
        self.assertIn('disabled', find(r.text, 'add-to-cart')[0]['attrs'])

    def test_m1_unknown_product_is_404(self):
        c = self.client()
        self.assertEqual(c.get('/product/no-such-thing').status, 404)

    def test_m1_browser_search_and_open_product(self):
        with browser() as b:
            page = b.new_page()
            page.goto(self.app.url + '/')
            page.fill('[data-testid=search]', 'kettle')
            page.press('[data-testid=search]', 'Enter')
            page.wait_for_selector('[data-testid=product][data-slug=gooseneck-kettle]', timeout=10000)
            page.wait_for_function("document.querySelectorAll('[data-testid=product]').length === 1", timeout=10000)
            page.click('[data-testid=product][data-slug=gooseneck-kettle] a[href*="/product/gooseneck-kettle"]')
            page.wait_for_url('**/product/gooseneck-kettle', timeout=10000)
            self.assertEqual(page.inner_text('[data-testid=product-name]').strip(), 'Gooseneck Kettle')
            self.assertEqual(page.inner_text('[data-testid=product-price]').strip(), '$54.50')
