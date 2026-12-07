import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import weather

HERE = Path(__file__).parent
DATA = Path(os.environ.get('DATA_DIR', HERE / 'data'))
RECENT = DATA / 'recent.json'
API = os.environ.get('WEATHER_API_URL', 'http://127.0.0.1:18099').rstrip('/')

app = FastAPI()
app.mount('/static', StaticFiles(directory=HERE / 'static'), name='static')
templates = Jinja2Templates(directory=HERE / 'templates')
CACHE = {}


class NotFound(Exception):
    pass


class Unavailable(Exception):
    pass


def api_get(path, **params):
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise NotFound() if e.code == 404 else Unavailable()
    except (OSError, ValueError):
        raise Unavailable()


def fetch(city):
    current = api_get('/v1/current', city=city)
    forecast = api_get('/v1/forecast', city=city, days=5)
    try:
        current['city'], current['temp_c'], current['condition']
        [(d['date'], d['min_c'], d['max_c'], d['condition']) for d in forecast['days']]
    except (KeyError, TypeError):
        raise Unavailable()
    return current, forecast


def load_recent():
    try:
        return [r for r in json.loads(RECENT.read_text()) if isinstance(r, str)]
    except (OSError, ValueError, TypeError):
        return []


def save_recent(recent):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = RECENT.with_suffix('.tmp')
    tmp.write_text(json.dumps(recent))
    tmp.replace(RECENT)


def lookup(city):
    """(result, error) for a non-blank city; updates the cache and the recent list."""
    global CACHE
    key, now = weather.cache_key(city), time.time()
    hit = weather.cached(CACHE, key, now)
    if hit is None:
        try:
            hit = fetch(city.strip())
        except NotFound:
            return None, 'City not found'
        except Unavailable:
            return None, 'Weather service unavailable'
        CACHE = weather.remember(CACHE, key, hit, now)
    save_recent(weather.push_recent(load_recent(), hit[0]['city']))
    return hit, None


def page(request, city='', unit='C'):
    unit = weather.normalize_unit(unit)
    result = error = None
    if city.strip():
        hit, error = lookup(city)
        if hit:
            result = weather.view(*hit, unit)
    return templates.TemplateResponse(request, 'index.html', dict(city=city.strip(), unit=unit, result=result, error=error,
                                                                    other='C' if unit == 'F' else 'F', recent=load_recent()))


@app.get('/')
def index(request: Request):
    return page(request)


@app.get('/weather')
def show(request: Request, city: str = '', unit: str = 'C'):
    return page(request, city, unit)
