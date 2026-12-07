"""Pure weather logic: temperature formatting, units, the cache and the recent-searches list."""
from decimal import ROUND_HALF_UP, Decimal

CACHE_SECONDS = 600
RECENT_MAX = 5


def normalize_unit(u):
    return 'F' if (u or '').strip().upper() == 'F' else 'C'


def cache_key(city):
    return (city or '').strip().casefold()


def fmt_c(c):
    v = Decimal(str(c)).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)
    return f"{v + 0:.1f} °C".replace('-0.0', '0.0')


def to_f(c):
    """Whole °F, halves away from zero (Decimal ROUND_HALF_UP rounds halves away from zero)."""
    f = Decimal(str(c)) * 9 / 5 + 32
    return int(f.quantize(Decimal('1'), rounding=ROUND_HALF_UP)) + 0


def fmt_temp(c, unit):
    return f"{to_f(c)} °F" if unit == 'F' else fmt_c(c)


def cached(cache, key, now):
    hit = cache.get(key)
    return hit[1] if hit and now - hit[0] < CACHE_SECONDS else None


def remember(cache, key, value, now):
    return {**cache, key: (now, value)}


def push_recent(recent, name):
    return ([name] + [r for r in recent if r != name])[:RECENT_MAX]


def view(current, forecast, unit):
    """The template's data for one result."""
    return dict(city=current['city'], temp=fmt_temp(current['temp_c'], unit), condition=current['condition'],
                days=[dict(date=d['date'], min=fmt_temp(d['min_c'], unit), max=fmt_temp(d['max_c'], unit),
                           condition=d['condition']) for d in forecast['days']])
