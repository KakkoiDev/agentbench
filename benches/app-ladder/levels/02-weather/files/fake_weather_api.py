#!/usr/bin/env python3
"""A fake weather API for developing the weather app (Python standard library only, deterministic data).

    python3 fake_weather_api.py [PORT]        (default port 18099), then WEATHER_API_URL=http://127.0.0.1:PORT

Endpoints (all JSON):
    GET /v1/current?city=NAME             200 {"city": "Paris", "country": "FR", "temp_c": 12.3, "condition": "Partly cloudy"}
    GET /v1/forecast?city=NAME&days=N     200 {"city": "Paris", "country": "FR", "days": [{"date": "2027-03-01",
                                               "min_c": 8.1, "max_c": 14.6, "condition": "Light rain"}, ...]}
                                          days: 1 to 7, default 5; the days start on 2027-03-01
    unknown city                          404 {"error": "city not found"}
    missing or empty city, bad days       400 {"error": "..."}
    city "Errorville"                     500 {"error": "internal error"}   (to try the app's failure handling)
    GET /_calls                           200 {"current": n, "forecast": n, "total": n}: /v1 requests served so far
    POST /_reset                          200 sets the counters back to 0

City names match case-insensitively, ignoring leading and trailing spaces; the answer carries the city's own spelling.
Temperatures are degrees Celsius with one decimal.
"""
import json
import sys
import threading
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

START = date(2027, 3, 1)

# name: (country, current temp_c, current condition, [(min_c, max_c, condition) for 7 days])
CITIES = {
    'Paris': ('FR', 12.3, 'Partly cloudy', [(8.1, 14.6, 'Light rain'), (7.5, 13.2, 'Cloudy'), (6.0, 12.5, 'Sunny'),
                                             (9.4, 16.8, 'Sunny'), (10.2, 17.5, 'Partly cloudy'), (8.8, 15.0, 'Showers'),
                                             (7.7, 13.9, 'Cloudy')]),
    'London': ('GB', 2.5, 'Light rain', [(-2.5, 4.5, 'Fog'), (0.0, 6.1, 'Light rain'), (1.3, 7.5, 'Cloudy'),
                                         (-0.5, 5.5, 'Sleet'), (2.2, 8.4, 'Showers'), (3.1, 9.0, 'Cloudy'),
                                         (1.8, 7.2, 'Light rain')]),
    'Moscow': ('RU', -22.5, 'Snow', [(-27.5, -20.1, 'Snow'), (-25.0, -17.5, 'Clear'), (-22.5, -12.5, 'Snow'),
                                     (-19.4, -11.2, 'Cloudy'), (-18.0, -9.9, 'Snow'), (-21.3, -14.6, 'Clear'),
                                     (-24.8, -16.0, 'Clear')]),
    'Oslo': ('NO', -17.8, 'Snow', [(-20.3, -12.5, 'Snow'), (-17.8, -10.0, 'Cloudy'), (-15.5, -7.5, 'Snow'),
                                   (-12.0, -2.5, 'Clear'), (-9.6, 0.4, 'Cloudy'), (-11.1, -3.3, 'Snow'),
                                   (-14.2, -6.7, 'Clear')]),
    'Helsinki': ('FI', -17.5, 'Clear', [(-21.0, -15.2, 'Clear'), (-19.9, -12.5, 'Snow'), (-17.5, -9.4, 'Cloudy'),
                                        (-16.2, -7.5, 'Snow'), (-13.0, -5.1, 'Clear'), (-14.8, -6.6, 'Cloudy'),
                                        (-18.3, -11.7, 'Snow')]),
    'New York': ('US', 18.6, 'Sunny', [(12.4, 21.3, 'Sunny'), (13.5, 22.5, 'Partly cloudy'), (11.0, 19.7, 'Showers'),
                                       (9.8, 17.5, 'Cloudy'), (10.6, 18.2, 'Sunny'), (12.5, 20.9, 'Sunny'),
                                       (14.1, 23.4, 'Thunderstorm')]),
    'São Paulo': ('BR', 27.0, 'Thunderstorm', [(21.2, 29.5, 'Thunderstorm'), (20.8, 30.1, 'Showers'),
                                              (22.5, 31.4, 'Sunny'), (21.9, 28.7, 'Thunderstorm'),
                                              (20.0, 27.5, 'Cloudy'), (19.6, 26.3, 'Showers'), (21.1, 29.0, 'Sunny')]),
    'Tokyo': ('JP', 9.4, 'Clear', [(4.2, 11.8, 'Clear'), (5.5, 12.5, 'Cloudy'), (3.9, 10.1, 'Light rain'),
                                   (2.5, 9.6, 'Clear'), (4.8, 13.0, 'Sunny'), (6.3, 14.4, 'Partly cloudy'),
                                   (5.0, 12.2, 'Showers')]),
    'Cairo': ('EG', 31.7, 'Sunny', [(19.5, 32.5, 'Sunny'), (20.1, 33.8, 'Sunny'), (18.7, 30.9, 'Sunny'),
                                    (17.5, 29.4, 'Windy'), (18.2, 31.0, 'Sunny'), (19.9, 33.1, 'Sunny'),
                                    (21.3, 34.6, 'Sunny')]),
    'Reykjavik': ('IS', 0.0, 'Windy', [(-4.5, 1.5, 'Windy'), (-3.2, 2.0, 'Snow'), (-5.5, -0.5, 'Clear'),
                                       (-2.1, 3.3, 'Sleet'), (-1.0, 4.4, 'Cloudy'), (-3.8, 0.7, 'Windy'),
                                       (-6.2, -1.4, 'Clear')]),
}
FAILING = {'errorville'}
LOOKUP = {name.casefold(): name for name in CITIES}


def current(name):
    country, temp, cond, _ = CITIES[name]
    return {'city': name, 'country': country, 'temp_c': temp, 'condition': cond}


def forecast(name, days):
    country, _, _, rows = CITIES[name]
    return {'city': name, 'country': country,
            'days': [{'date': (START + timedelta(days=i)).isoformat(), 'min_c': lo, 'max_c': hi, 'condition': cond}
                     for i, (lo, hi, cond) in enumerate(rows[:days])]}


def answer(path, query):
    """(status, body) for a /v1 request."""
    city = (query.get('city') or [''])[0].strip()
    if not city:
        return 400, {'error': 'missing city'}
    if city.casefold() in FAILING:
        return 500, {'error': 'internal error'}
    name = LOOKUP.get(city.casefold())
    if name is None:
        return 404, {'error': 'city not found'}
    if path == '/v1/current':
        return 200, current(name)
    try:
        days = int((query.get('days') or ['5'])[0])
    except ValueError:
        return 400, {'error': 'days must be a number from 1 to 7'}
    if not 1 <= days <= 7:
        return 400, {'error': 'days must be a number from 1 to 7'}
    return 200, forecast(name, days)


class Handler(BaseHTTPRequestHandler):
    def send_json(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        calls, lock = self.server.calls, self.server.lock
        if url.path == '/_calls':
            with lock:
                return self.send_json(200, dict(calls))
        if url.path in ('/v1/current', '/v1/forecast'):
            with lock:
                calls[url.path.rsplit('/', 1)[1]] += 1
                calls['total'] += 1
            return self.send_json(*answer(url.path, parse_qs(url.query)))
        self.send_json(404, {'error': 'no such endpoint'})

    def do_POST(self):
        if urlparse(self.path).path == '/_reset':
            with self.server.lock:
                self.server.calls.update(current=0, forecast=0, total=0)
            return self.send_json(200, dict(self.server.calls))
        self.send_json(404, {'error': 'no such endpoint'})

    def log_message(self, *args):
        pass


def make_server(port=0, host='127.0.0.1'):
    """A server on host:port (0: any free port); run it with serve_forever(). server.server_address[1] is the port."""
    server = ThreadingHTTPServer((host, port), Handler)
    server.calls, server.lock = {'current': 0, 'forecast': 0, 'total': 0}, threading.Lock()
    return server


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18099
    server = make_server(port)
    print(f'fake weather API on http://127.0.0.1:{port}', flush=True)
    server.serve_forever()
