"""Hidden tests for 02-weather. Each test class runs its own fake weather API (a copy of files/fake_weather_api.py) on a
free port and gives its URL to the app as WEATHER_API_URL."""
import json
import re
import threading
import urllib.request
from decimal import ROUND_HALF_UP, Decimal
from html.parser import HTMLParser
from urllib.parse import quote

from ladder_test import *

import fake_weather_api as fake


class _StartTags(HTMLParser):
    def __init__(self, tid):
        super().__init__()
        self.tid, self.found = tid, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get('data-testid') == self.tid:
            self.found.append(a)


def tag_attrs(html, tid):
    """The attributes of every element with data-testid=tid (start tags only: robust to void elements inside it)."""
    p = _StartTags(tid)
    p.feed(html)
    return p.found


def c_text(c):
    return f'{Decimal(str(c)):.1f} °C'


def f_text(c):
    f = (Decimal(str(c)) * 9 / 5 + 32).quantize(Decimal('1'), rounding=ROUND_HALF_UP)
    return f'{int(f)} °F'


def expected(name, unit='C'):
    country, temp, cond, rows = fake.CITIES[name]
    fmt = f_text if unit == 'F' else c_text
    return dict(city=name, temp=fmt(temp), condition=cond,
                days=[(fake.forecast(name, 5)['days'][i]['date'], fmt(lo), fmt(hi), dc) for i, (lo, hi, dc) in enumerate(rows[:5])])


def texts(r, tid):
    return [e['text'] for e in r.testids(tid)]


def one(r, tid):
    found = texts(r, tid)
    assert len(found) == 1, f'expected one {tid} element, found {len(found)}: {found}'
    return found[0]


def result(r):
    """What a /weather page shows."""
    return dict(city=one(r, 'city-name'), temp=one(r, 'current-temp'), condition=one(r, 'current-condition'),
                days=list(zip(texts(r, 'forecast-date'), texts(r, 'forecast-min'), texts(r, 'forecast-max'), texts(r, 'forecast-condition'))))


class WeatherTest(AppTest):
    """An app with its own fake weather API."""
    API_UP = True

    @classmethod
    def setUpClass(cls):
        cls.api = fake.make_server(0)
        cls.api_url = f'http://127.0.0.1:{cls.api.server_address[1]}'
        threading.Thread(target=cls.api.serve_forever, daemon=True).start()
        if cls.API_UP:
            cls.ENV = {'WEATHER_API_URL': cls.api_url}
        else:   # a port nothing listens on
            cls.ENV = {'WEATHER_API_URL': f'http://127.0.0.1:{free_port()}'}
        try:
            super().setUpClass()
        except BaseException:
            cls.api.shutdown()
            raise

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls.api.shutdown()
        cls.api.server_close()

    def calls(self):
        with urllib.request.urlopen(self.api_url + '/_calls', timeout=5) as r:
            return json.loads(r.read())

    def weather(self, city, unit=None, c=None):
        q = f'/weather?city={quote(city)}' + (f'&unit={unit}' if unit else '')
        r = (c or self.client()).get(q)
        self.assertEqual(r.status, 200, f'GET {q} answered {r.status}')
        return r

    def restart(self):
        self.app.log.close()   # an unclosed log prints a ResourceWarning into the -v output
        self.app.restart()


def tid(page, name):
    return page.locator(f'[data-testid="{name}"]')


class M1Current(WeatherTest):
    def test_m1_current_weather(self):
        r = self.weather('Paris')
        self.assertEqual(one(r, 'city-name'), 'Paris')
        self.assertEqual(one(r, 'current-temp'), '12.3 °C')
        self.assertEqual(one(r, 'current-condition'), 'Partly cloudy')

    def test_m1_city_spelled_as_the_api_answers(self):
        r = self.weather('  new york ')
        self.assertEqual(one(r, 'city-name'), 'New York')
        self.assertEqual(one(r, 'current-temp'), '18.6 °C')
        self.assertEqual(one(r, 'current-condition'), 'Sunny')

    def test_m1_non_ascii_city(self):
        r = self.weather('são paulo')
        self.assertEqual(one(r, 'city-name'), 'São Paulo')
        self.assertEqual(one(r, 'current-temp'), '27.0 °C')
        self.assertEqual(one(r, 'current-condition'), 'Thunderstorm')

    def test_m1_negative_and_zero_celsius(self):
        self.assertEqual(one(self.weather('Moscow'), 'current-temp'), '-22.5 °C')
        self.assertEqual(one(self.weather('Reykjavik'), 'current-temp'), '0.0 °C')

    def test_m1_ui_search(self):
        from playwright.sync_api import expect
        with browser() as b:
            page = b.new_page()
            page.goto(self.app.url + '/')
            tid(page, 'city-input').fill('Tokyo')
            tid(page, 'search-button').click()
            expect(tid(page, 'city-name')).to_have_text('Tokyo')
            expect(tid(page, 'current-temp')).to_have_text('9.4 °C')
            expect(tid(page, 'current-condition')).to_have_text('Clear')


class M2Forecast(WeatherTest):
    def test_m2_five_day_forecast(self):
        r = self.weather('Paris')
        self.assertEqual(len(tag_attrs(r.text, 'forecast-day')), 5)
        self.assertEqual(result(r)['days'], expected('Paris')['days'])
        self.assertEqual(result(r)['days'][0], ('2027-03-01', '8.1 °C', '14.6 °C', 'Light rain'))

    def test_m2_forecast_negative_and_zero(self):
        r = self.weather('London')
        self.assertEqual(result(r)['days'], expected('London')['days'])
        self.assertEqual(result(r)['days'][1][1], '0.0 °C')

    def test_m2_each_day_holds_its_values(self):
        r = self.weather('Cairo')
        # the four values of a day are inside that day's forecast-day element
        days = re.split(r'<[^>]*data-testid="forecast-day"', r.text)[1:]
        self.assertEqual(len(days), 5)
        for chunk, (date, lo, hi, cond) in zip(days, expected('Cairo')['days']):
            self.assertEqual(texts(Response(200, {}, chunk, ''), 'forecast-date')[:1], [date])
            self.assertEqual(texts(Response(200, {}, chunk, ''), 'forecast-min')[:1], [lo])
            self.assertEqual(texts(Response(200, {}, chunk, ''), 'forecast-max')[:1], [hi])

    def test_m2_ui_forecast_after_search(self):
        from playwright.sync_api import expect
        with browser() as b:
            page = b.new_page()
            page.goto(self.app.url + '/')
            tid(page, 'city-input').fill('Tokyo')
            tid(page, 'search-button').click()
            expect(tid(page, 'forecast-day')).to_have_count(5)
            expect(tid(page, 'forecast-date')).to_have_text([d[0] for d in expected('Tokyo')['days']])
            expect(tid(page, 'forecast-max')).to_have_text([d[2] for d in expected('Tokyo')['days']])


class M3Units(WeatherTest):
    def test_m3_fahrenheit_rounding(self):
        cases = {'London': '37 °F', 'Moscow': '-9 °F', 'Oslo': '0 °F', 'Helsinki': '1 °F', 'Paris': '54 °F',
                 'Reykjavik': '32 °F', 'São Paulo': '81 °F', 'Tokyo': '49 °F'}
        got = {city: one(self.weather(city, 'F'), 'current-temp') for city in cases}
        self.assertEqual(got, cases)

    def test_m3_fahrenheit_forecast(self):
        r = self.weather('Moscow', 'F')
        self.assertEqual(result(r)['days'], expected('Moscow', 'F')['days'])
        self.assertEqual([d[1] for d in result(r)['days']], ['-18 °F', '-13 °F', '-9 °F', '-3 °F', '0 °F'])
        r = self.weather('Helsinki', 'F')
        self.assertEqual(result(r)['days'], expected('Helsinki', 'F')['days'])

    def test_m3_default_and_unknown_unit_is_celsius(self):
        self.assertEqual(one(self.weather('Oslo'), 'current-temp'), '-17.8 °C')
        self.assertEqual(one(self.weather('Oslo', 'C'), 'current-temp'), '-17.8 °C')
        self.assertEqual(one(self.weather('Oslo', 'K'), 'current-temp'), '-17.8 °C')

    def test_m3_ui_unit_toggle(self):
        from playwright.sync_api import expect
        with browser() as b:
            page = b.new_page()
            page.goto(self.app.url + '/weather?city=London')
            expect(tid(page, 'current-temp')).to_have_text('2.5 °C')
            tid(page, 'unit-toggle').click()
            expect(tid(page, 'current-temp')).to_have_text('37 °F')
            expect(tid(page, 'forecast-min')).to_have_text([d[1] for d in expected('London', 'F')['days']])
            expect(tid(page, 'city-name')).to_have_text('London')
            tid(page, 'unit-toggle').click()
            expect(tid(page, 'current-temp')).to_have_text('2.5 °C')


class M4Errors(WeatherTest):
    def assertError(self, r, message):
        self.assertEqual(texts(r, 'error'), [message])
        self.assertEqual(texts(r, 'current-temp'), [])
        self.assertEqual(tag_attrs(r.text, 'forecast-day'), [])

    def test_m4_unknown_city(self):
        self.assertError(self.weather('Atlantis'), 'City not found')

    def test_m4_api_failure(self):
        self.assertError(self.weather('Errorville'), 'Weather service unavailable')

    def test_m4_still_works_after_errors(self):
        self.weather('Atlantis')
        self.weather('Errorville')
        r = self.weather('Cairo')
        self.assertEqual(one(r, 'current-temp'), '31.7 °C')
        self.assertEqual(texts(r, 'error'), [])

    def test_m4_blank_city_no_call_no_error(self):
        before = self.calls()['total']
        for q in ('/', '/weather', '/weather?city=', '/weather?city=%20%20'):
            r = self.client().get(q)
            self.assertEqual(r.status, 200, q)
            self.assertEqual(texts(r, 'error'), [], q)
            self.assertEqual(texts(r, 'current-temp'), [], q)
        self.assertEqual(self.calls()['total'], before)

    def test_m4_ui_error_message(self):
        from playwright.sync_api import expect
        with browser() as b:
            page = b.new_page()
            page.goto(self.app.url + '/')
            tid(page, 'city-input').fill('Atlantis')
            tid(page, 'search-button').click()
            expect(tid(page, 'error')).to_have_text('City not found')
            tid(page, 'city-input').fill('Paris')
            tid(page, 'search-button').click()
            expect(tid(page, 'current-temp')).to_have_text('12.3 °C')
            expect(tid(page, 'error')).to_have_count(0)


class M4ApiDown(WeatherTest):
    API_UP = False

    def test_m4_api_unreachable(self):
        r = self.weather('Paris')
        self.assertEqual(texts(r, 'error'), ['Weather service unavailable'])
        self.assertEqual(texts(r, 'current-temp'), [])
        self.assertEqual(self.client().get('/').status, 200)


class M5Cache(WeatherTest):
    def test_m5_same_city_is_cached(self):
        before = self.calls()
        self.assertEqual(one(self.weather('Tokyo'), 'current-temp'), '9.4 °C')
        first = self.calls()
        self.assertEqual((first['current'] - before['current'], first['forecast'] - before['forecast']), (1, 1),
                         'one search: one /v1/current and one /v1/forecast call')
        self.assertEqual(one(self.weather('Tokyo'), 'current-temp'), '9.4 °C')
        self.assertEqual(one(self.weather('tokyo'), 'current-temp'), '9.4 °C')
        self.assertEqual(one(self.weather('  TOKYO  ', 'F'), 'city-name'), 'Tokyo')
        self.assertEqual(len(texts(self.weather('Tokyo', 'F'), 'forecast-max')), 5)
        self.assertEqual(self.calls()['total'], first['total'], 'the same city again within 10 minutes must not call the API')

    def test_m5_cache_is_per_city(self):
        self.weather('Oslo')
        before = self.calls()['total']
        self.assertEqual(one(self.weather('Helsinki'), 'current-temp'), '-17.5 °C')
        self.assertEqual(self.calls()['total'], before + 2)
        self.assertEqual(one(self.weather('Oslo'), 'current-temp'), '-17.8 °C')
        self.assertEqual(self.calls()['total'], before + 2)

    def test_m5_errors_are_not_cached(self):
        before = self.calls()['total']
        self.weather('Atlantis')
        middle = self.calls()['total']
        self.assertGreater(middle, before)
        self.assertEqual(texts(self.weather('Atlantis'), 'error'), ['City not found'])
        self.assertGreater(self.calls()['total'], middle, 'a not-found answer must not be cached')


class M5Recent(WeatherTest):
    def recent(self, path='/'):
        r = self.client().get(path)
        self.assertEqual(r.status, 200)
        return texts(r, 'recent-search')

    def test_m5_recent_searches(self):
        self.assertEqual(self.recent(), [])
        for city in ('Paris', 'London', 'tokyo', 'Cairo', 'Oslo', 'Moscow'):
            self.weather(city)
        self.assertEqual(self.recent(), ['Moscow', 'Oslo', 'Cairo', 'Tokyo', 'London'])
        self.weather(' london ')
        self.assertEqual(self.recent(), ['London', 'Moscow', 'Oslo', 'Cairo', 'Tokyo'])
        self.weather('Atlantis')
        self.weather('Errorville')
        self.assertEqual(self.recent(), ['London', 'Moscow', 'Oslo', 'Cairo', 'Tokyo'])
        self.assertEqual(self.recent('/weather?city=Moscow'), ['Moscow', 'London', 'Oslo', 'Cairo', 'Tokyo'])
        self.restart()
        self.assertEqual(self.recent(), ['Moscow', 'London', 'Oslo', 'Cairo', 'Tokyo'])
        self.weather('são paulo')
        self.assertEqual(self.recent(), ['São Paulo', 'Moscow', 'London', 'Oslo', 'Cairo'])

    def test_m5_ui_recent_search_link(self):
        from playwright.sync_api import expect
        self.weather('Reykjavik')
        self.weather('New York')
        with browser() as b:
            page = b.new_page()
            page.goto(self.app.url + '/')
            tid(page, 'recent-search').filter(has_text='Reykjavik').click()
            expect(tid(page, 'city-name')).to_have_text('Reykjavik')
            expect(tid(page, 'current-temp')).to_have_text('0.0 °C')
            expect(tid(page, 'recent-search').first).to_have_text('Reykjavik')
