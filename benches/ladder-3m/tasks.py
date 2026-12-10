"""ladder-3m: three-minute agent tasks, the third rung (2026-12-10, see ladder-1m/tasks.py and benches/ladder.py).
More code per task than ladder-2m: a class with a capacity rule, a two-way converter with validation, a grouped report
from CSV text, moving a function across files, rules that interact. Each task stops after 180 s.

    .venv/bin/python benches/ladder-3m/tasks.py     # validate every task
"""
import importlib.util, sys
from pathlib import Path

_v1 = importlib.util.spec_from_file_location('agentic_v1_tasks', Path(__file__).resolve().parents[1] / 'agentic-v1' / 'tasks.py')
V1 = importlib.util.module_from_spec(_v1)
_v1.loader.exec_module(V1)
write_files, run_hidden, run_visible = V1.write_files, V1.run_hidden, V1.run_visible

LIMIT = 180
TASKS = {}

TASKS['lru-cache'] = dict(
    area='a class with a capacity rule', timeout=LIMIT,
    instruction="""Implement the LRUCache class in lru.py:
- `LRUCache(capacity)`: capacity is a positive int, else ValueError.
- `get(key)`: the value, or None when missing; a get counts as a use.
- `put(key, value)`: add or update (an update counts as a use); when a new key would exceed the capacity, first remove the least recently used key.
- `len(cache)`: how many keys it holds.
Make `python3 -m unittest` pass.""",
    files={
        'lru.py': 'class LRUCache:\n    """A least-recently-used cache (see the task)."""\n\n    def __init__(self, capacity):\n        raise NotImplementedError\n',
        'test_lru.py': '''import unittest
from lru import LRUCache


class T(unittest.TestCase):
    def test_evicts_least_recent(self):
        c = LRUCache(2)
        c.put("a", 1); c.put("b", 2)
        c.get("a")
        c.put("c", 3)
        self.assertIsNone(c.get("b"))
        self.assertEqual(c.get("a"), 1)
        self.assertEqual(len(c), 2)
''',
    },
    hidden='''import unittest
from lru import LRUCache


class H(unittest.TestCase):
    def test_rules(self):
        c = LRUCache(2)
        c.put("a", 1); c.put("b", 2)
        c.put("a", 10)          # update = use
        c.put("c", 3)           # evicts b
        self.assertIsNone(c.get("b"))
        self.assertEqual(c.get("a"), 10)
        self.assertEqual(c.get("c"), 3)
        self.assertEqual(len(c), 2)
        self.assertIsNone(c.get("zzz"))

    def test_capacity_one_and_bad(self):
        c = LRUCache(1)
        c.put(1, "x"); c.put(2, "y")
        self.assertIsNone(c.get(1)); self.assertEqual(c.get(2), "y")
        for bad in (0, -1):
            with self.assertRaises(ValueError):
                LRUCache(bad)
''',
    fix={'lru.py': lambda s: '''from collections import OrderedDict


class LRUCache:
    def __init__(self, capacity):
        if not isinstance(capacity, int) or capacity < 1:
            raise ValueError(capacity)
        self.capacity, self.d = capacity, OrderedDict()

    def get(self, key):
        if key not in self.d:
            return None
        self.d.move_to_end(key)
        return self.d[key]

    def put(self, key, value):
        if key in self.d:
            self.d.move_to_end(key)
        elif len(self.d) >= self.capacity:
            self.d.popitem(last=False)
        self.d[key] = value

    def __len__(self):
        return len(self.d)
'''},
)

TASKS['roman'] = dict(
    area='a two-way converter with validation', timeout=LIMIT,
    instruction="""In roman.py implement:
- `to_roman(n)`: 1..3999 to a Roman numeral in the standard form ("IV", "IX", "XL", "XC", "CD", "CM" subtractions); anything else raises ValueError.
- `from_roman(s)`: the reverse; only standard-form numerals are valid ("IIII", "VX", "IC", "MMMM", "" raise ValueError).
Make `python3 -m unittest` pass.""",
    files={
        'roman.py': 'def to_roman(n):\n    raise NotImplementedError\n\n\ndef from_roman(s):\n    raise NotImplementedError\n',
        'test_roman.py': '''import unittest
from roman import to_roman, from_roman


class T(unittest.TestCase):
    def test_both_ways(self):
        self.assertEqual(to_roman(1994), "MCMXCIV")
        self.assertEqual(from_roman("MCMXCIV"), 1994)
''',
    },
    hidden='''import unittest
from roman import to_roman, from_roman


class H(unittest.TestCase):
    def test_round_trip(self):
        for n in (1, 4, 9, 14, 40, 90, 400, 1994, 2024, 3999):
            self.assertEqual(from_roman(to_roman(n)), n)
        self.assertEqual(to_roman(3999), "MMMCMXCIX")

    def test_bad(self):
        for n in (0, 4000, -5):
            with self.assertRaises(ValueError):
                to_roman(n)
        for s in ("IIII", "VX", "IC", "MMMM", "", "ABC"):
            with self.assertRaises(ValueError, msg=s):
                from_roman(s)
''',
    fix={'roman.py': lambda s: '''VALS = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
        (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]


def to_roman(n):
    if not isinstance(n, int) or not 1 <= n <= 3999:
        raise ValueError(n)
    out = ""
    for v, r in VALS:
        while n >= v:
            out += r; n -= v
    return out


def from_roman(s):
    table = {to_roman(n): n for n in range(1, 4000)}
    if s not in table:
        raise ValueError(s)
    return table[s]
'''},
)

TASKS['sales-report'] = dict(
    area='a grouped report from CSV text', timeout=LIMIT,
    instruction="""`category_totals(csv_text)` in report.py reads CSV text with a header row `date,category,amount` and returns a list of
(category, total) tuples, totals rounded to 2 decimals, sorted by total descending, then category name ascending.
Category names are trimmed and compared case-insensitively (reported in lower case); rows with an empty or non-numeric
amount are skipped. Fields may be quoted (a quoted category can contain a comma). Fix it so `python3 -m unittest` passes.""",
    files={
        'report.py': '''def category_totals(csv_text):
    totals = {}
    for line in csv_text.splitlines()[1:]:
        date, category, amount = line.split(",")
        totals[category] = totals.get(category, 0) + float(amount)
    return sorted(totals.items())
''',
        'test_report.py': '''import unittest
from report import category_totals


class T(unittest.TestCase):
    def test_basic(self):
        text = "date,category,amount\\n2026-01-01,Food,10.50\\n2026-01-02,Rent,500\\n2026-01-03,food ,4.25\\n"
        self.assertEqual(category_totals(text), [("rent", 500.0), ("food", 14.75)])
''',
    },
    hidden='''import unittest
from report import category_totals


class H(unittest.TestCase):
    def test_all(self):
        text = ('date,category,amount\\n'
                '2026-01-01,Food,10.50\\n2026-01-02,Rent,500\\n2026-01-03, food ,4.25\\n'
                '2026-01-04,"Travel, work",20\\n2026-01-05,Books,20\\n2026-01-06,Books,\\n2026-01-07,Books,abc\\n')
        self.assertEqual(category_totals(text), [("rent", 500.0), ("books", 20.0), ("travel, work", 20.0), ("food", 14.75)])

    def test_empty(self):
        self.assertEqual(category_totals("date,category,amount\\n"), [])
''',
    fix={'report.py': lambda s: '''import csv, io


def category_totals(csv_text):
    totals = {}
    rows = csv.reader(io.StringIO(csv_text))
    next(rows, None)
    for row in rows:
        if len(row) != 3:
            continue
        _, category, amount = row
        try:
            value = float(amount)
        except ValueError:
            continue
        key = category.strip().lower()
        totals[key] = totals.get(key, 0) + value
    return sorted(((k, round(v, 2)) for k, v in totals.items()), key=lambda kv: (-kv[1], kv[0]))
'''},
)

TASKS['move-function'] = dict(
    area='move a function to a new module and update its users', timeout=LIMIT,
    instruction="""Move `format_price` out of shop.py into a new module money.py (same behaviour), and make shop.py and invoice.py import it from
money.py. shop.py must no longer define it. Make `python3 -m unittest` pass.""",
    files={
        'shop.py': '''def format_price(cents):
    """12345 -> "$123.45"; negative amounts as "-$1.50"."""
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}${cents // 100}.{cents % 100:02d}"


def line(name, cents):
    return f"{name}: {format_price(cents)}"
''',
        'invoice.py': '''from shop import format_price


def total_line(items):
    return "Total: " + format_price(sum(c for _, c in items))
''',
        'test_money.py': '''import unittest


class T(unittest.TestCase):
    def test_moved(self):
        from money import format_price
        self.assertEqual(format_price(12345), "$123.45")
        import shop
        self.assertFalse(hasattr(shop, "format_price") and shop.format_price.__module__ == "shop")
''',
    },
    hidden='''import unittest, pathlib


class H(unittest.TestCase):
    def test_moved_and_used(self):
        from money import format_price
        self.assertEqual(format_price(-150), "-$1.50")
        self.assertEqual(format_price(5), "$0.05")
        import shop, invoice
        self.assertNotIn("def format_price", pathlib.Path(shop.__file__).read_text())
        self.assertIn("money", pathlib.Path(invoice.__file__).read_text())
        self.assertEqual(shop.line("pen", 150), "pen: $1.50")
        self.assertEqual(invoice.total_line([("a", 100), ("b", 250)]), "Total: $3.50")
''',
    fix={'shop.py': lambda s: 'from money import format_price\n\n\ndef line(name, cents):\n    return f"{name}: {format_price(cents)}"\n',
         'invoice.py': lambda s: s.replace('from shop import', 'from money import'),
         'money.py': lambda s: '''def format_price(cents):
    """12345 -> "$123.45"; negative amounts as "-$1.50"."""
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}${cents // 100}.{cents % 100:02d}"
'''},
)

TASKS['discount-rules'] = dict(
    area='rules that interact, from a written spec', timeout=LIMIT,
    instruction="""`price(order)` in pricing.py returns the order's price in cents. An order is a dict: `items` (list of (sku, unit_cents, qty)),
`member` (bool), `coupon` (str or None). Rules, applied in this order:
1. Subtotal = sum of unit_cents * qty.
2. Bulk: an item line with qty >= 10 gets 10% off that line (rounded down to a cent).
3. Member: 5% off the result of step 2 (rounded down).
4. Coupon "SAVE500": 500 cents off, but only if the amount after step 3 is at least 2000; never below 0. Any other coupon raises ValueError.
Fix pricing.py so `python3 -m unittest` passes.""",
    files={
        'pricing.py': '''def price(order):
    total = sum(unit * qty for _, unit, qty in order["items"])
    if order.get("member"):
        total = total * 95 // 100
    for _, unit, qty in order["items"]:
        if qty >= 10:
            total -= unit * qty // 10
    if order.get("coupon") == "SAVE500":
        total -= 500
    return total
''',
        'test_pricing.py': '''import unittest
from pricing import price


class T(unittest.TestCase):
    def test_bulk_then_member(self):
        order = {"items": [("a", 199, 10), ("b", 1000, 1)], "member": True, "coupon": None}
        self.assertEqual(price(order), 2651)
''',
    },
    hidden='''import unittest
from pricing import price


class H(unittest.TestCase):
    def test_order_of_rules(self):
        self.assertEqual(price({"items": [("a", 199, 10), ("b", 1000, 1)], "member": True, "coupon": None}), 2651)
        self.assertEqual(price({"items": [("a", 199, 10), ("b", 1000, 1)], "member": True, "coupon": "SAVE500"}), 2151)

    def test_coupon_threshold(self):
        self.assertEqual(price({"items": [("a", 1999, 1)], "member": False, "coupon": "SAVE500"}), 1999)
        self.assertEqual(price({"items": [("a", 2000, 1)], "member": False, "coupon": "SAVE500"}), 1500)

    def test_bad_coupon(self):
        with self.assertRaises(ValueError):
            price({"items": [("a", 100, 1)], "member": False, "coupon": "FREE"})
''',
    fix={'pricing.py': lambda s: '''def price(order):
    total = 0
    for _, unit, qty in order["items"]:
        line = unit * qty
        if qty >= 10:
            line = line * 90 // 100
        total += line
    if order.get("member"):
        total = total * 95 // 100
    coupon = order.get("coupon")
    if coupon not in (None, "SAVE500"):
        raise ValueError(coupon)
    if coupon == "SAVE500" and total >= 2000:
        total = max(0, total - 500)
    return total
'''},
)

def validate():
    """agentic-v1's check, allowing a reference fix to create a file (move-function's money.py)."""
    import tempfile
    bad = 0
    for name, task in TASKS.items():
        with tempfile.TemporaryDirectory() as start, tempfile.TemporaryDirectory() as fixed:
            write_files(task, start)
            passed, total, _ = run_hidden(task, start)
            write_files(task, fixed)
            for rel, change in task['fix'].items():
                p = Path(fixed, rel)
                p.write_text(change(p.read_text() if p.exists() else ''))
            fpassed, ftotal, out = run_hidden(task, fixed)
            vis_ok, vis_out = run_visible(fixed)
            ok = ftotal and fpassed == ftotal and passed < (total or 1) and vis_ok
            print(f"{'ok  ' if ok else 'FAIL'} {name}: start {passed}/{total}, reference fix {fpassed}/{ftotal}, visible tests with fix {'pass' if vis_ok else 'FAIL'}")
            if not ok:
                bad += 1
                print(out[-1500:], vis_out[-800:])
    return bad

if __name__ == '__main__':
    sys.exit(1 if validate() else 0)
