"""ladder-5m: five-minute agent tasks, the fifth and top rung (2026-12-10, see ladder-1m/tasks.py and benches/ladder.py).
Written when Inkling 2 Mini passed ladder-4m. Each task needs a plan over several files or an algorithm with real edge
cases: a CSV reader with quoting, a build order with cycles, a package whose bug sits behind two layers, a sliding-window
rate limiter, a ledger split across modules. Each task stops after 300 s.

    .venv/bin/python benches/ladder-5m/tasks.py     # validate every task
"""
import importlib.util, sys
from pathlib import Path

_l3 = importlib.util.spec_from_file_location('ladder_3m_tasks', Path(__file__).resolve().parents[1] / 'ladder-3m' / 'tasks.py')
L3 = importlib.util.module_from_spec(_l3)
_l3.loader.exec_module(L3)
write_files, run_hidden, run_visible = L3.write_files, L3.run_hidden, L3.run_visible

LIMIT = 300
TASKS = {}

TASKS['csv-reader'] = dict(
    area='a CSV reader with quoting rules', timeout=LIMIT,
    instruction="""Implement `parse(text)` in csvread.py without the csv module: it returns a list of rows, each a list of strings.
- Fields are separated by commas, rows by "\\n" or "\\r\\n". A trailing newline at the end of the text does not make an empty row; empty text gives [].
- A field may be quoted with double quotes: inside it, commas and newlines are literal and "" stands for one quote character. Spaces are kept as they are.
- Malformed input raises ValueError: a quote that is never closed, or text right after a closing quote other than a comma or end of row ('"ab"c').
Make `python3 -m unittest` pass.""",
    files={
        'csvread.py': 'def parse(text):\n    """Rows of a CSV text (see the task)."""\n    raise NotImplementedError\n',
        'test_csvread.py': '''import unittest
from csvread import parse


class T(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(parse("a,b\\n1,2\\n"), [["a", "b"], ["1", "2"]])

    def test_quotes(self):
        self.assertEqual(parse('x,"y, z"'), [["x", "y, z"]])
''',
    },
    hidden='''import unittest
from csvread import parse


class H(unittest.TestCase):
    def test_rows(self):
        self.assertEqual(parse(""), [])
        self.assertEqual(parse("a,b\\r\\n1,2"), [["a", "b"], ["1", "2"]])
        self.assertEqual(parse("a,,b\\n,\\n"), [["a", "", "b"], ["", ""]])
        self.assertEqual(parse(" a , b "), [[" a ", " b "]])

    def test_quoting(self):
        self.assertEqual(parse('"he said ""hi""",2'), [['he said "hi"', "2"]])
        self.assertEqual(parse('"line1\\nline2",x\\ny,z'), [["line1\\nline2", "x"], ["y", "z"]])
        self.assertEqual(parse('"",""'), [["", ""]])

    def test_errors(self):
        for bad in ['"open', 'a,"b', '"ab"c', '"x""']:
            with self.assertRaises(ValueError, msg=bad):
                parse(bad)
''',
    fix={'csvread.py': lambda s: '''def parse(text):
    rows, row, field, i, n = [], [], "", 0, len(text)
    if not text:
        return []
    while i < n:
        c = text[i]
        if c == '"' and field == "":
            i += 1
            while True:
                if i >= n:
                    raise ValueError("unclosed quote")
                if text[i] == '"':
                    if text[i + 1:i + 2] == '"':
                        field += '"'; i += 2; continue
                    i += 1
                    break
                field += text[i]; i += 1
            if i < n and text[i] not in ",\\r\\n":
                raise ValueError("text after closing quote")
            quoted = True
            continue
        if c == ",":
            row.append(field); field = ""; i += 1
        elif c in "\\r\\n":
            if c == "\\r" and text[i + 1:i + 2] == "\\n":
                i += 1
            row.append(field); rows.append(row); row, field = [], ""; i += 1
        else:
            field += c; i += 1
    if field or row or not text.endswith(("\\n", "\\r")):
        row.append(field); rows.append(row)
    return rows
'''},
)

TASKS['build-order'] = dict(
    area='a build order with cycle detection', timeout=LIMIT,
    instruction="""Implement `build_order(deps)` in order.py. deps maps a target to the list of targets it needs; a needed target that is not a key has no needs of its own.
- Return every target (keys and needed ones) in an order where each comes after everything it needs.
- Among targets that are ready at the same time, take them alphabetically (so the answer is unique).
- A cycle raises CycleError (defined in order.py) whose `cycle` attribute is the list of targets on one cycle, starting at its alphabetically smallest member and following the needs, e.g. ["a", "b", "c"] for a needs b, b needs c, c needs a.
Make `python3 -m unittest` pass.""",
    files={
        'order.py': '''class CycleError(Exception):
    def __init__(self, cycle):
        super().__init__(" -> ".join(cycle))
        self.cycle = cycle


def build_order(deps):
    """Targets in build order (see the task)."""
    raise NotImplementedError
''',
        'test_order.py': '''import unittest
from order import build_order, CycleError


class T(unittest.TestCase):
    def test_order(self):
        self.assertEqual(build_order({"app": ["lib", "cfg"], "lib": ["cfg"]}), ["cfg", "lib", "app"])

    def test_cycle(self):
        with self.assertRaises(CycleError):
            build_order({"a": ["b"], "b": ["a"]})
''',
    },
    hidden='''import unittest
from order import build_order, CycleError


class H(unittest.TestCase):
    def test_orders(self):
        self.assertEqual(build_order({}), [])
        self.assertEqual(build_order({"z": [], "a": []}), ["a", "z"])
        self.assertEqual(build_order({"app": ["lib", "cfg"], "lib": ["cfg"]}), ["cfg", "lib", "app"])
        self.assertEqual(build_order({"d": ["b", "c"], "b": ["a"], "c": ["a"]}), ["a", "b", "c", "d"])
        self.assertEqual(build_order({"x": ["m"], "y": []}), ["m", "x", "y"])

    def test_cycles(self):
        with self.assertRaises(CycleError) as e:
            build_order({"c": ["a"], "a": ["b"], "b": ["c"], "z": []})
        self.assertEqual(e.exception.cycle, ["a", "b", "c"])
        with self.assertRaises(CycleError) as e:
            build_order({"s": ["s"]})
        self.assertEqual(e.exception.cycle, ["s"])
''',
    fix={'order.py': lambda s: s.split('def build_order')[0] + '''def build_order(deps):
    needs = {t: set(d) for t, d in deps.items()}
    for d in deps.values():
        for t in d:
            needs.setdefault(t, set())
    done, out = set(), []
    while len(out) < len(needs):
        ready = sorted(t for t in needs if t not in done and needs[t] <= done)
        if not ready:
            left = sorted(t for t in needs if t not in done)
            for start in left:
                path, t = [], start
                while t not in path:
                    path.append(t)
                    t = min(x for x in needs[t] if x not in done)
                cyc = path[path.index(t):]
                k = cyc.index(min(cyc))
                raise CycleError(cyc[k:] + cyc[:k])
        done.add(ready[0]); out.append(ready[0])
    return out
'''},
)

TASKS['layered-bug'] = dict(
    area='a bug two layers below the symptom', timeout=LIMIT,
    instruction="""A small shop package: models.py (Item), pricing.py (prices with tax), invoice.py (invoice lines and total). Some invoice totals are off by a cent: test_invoice.py shows one. Find the real cause and fix it there (do not special-case the invoice). Money is in integer cents; tax is computed per line and rounds half up to the cent (12.5 cents of tax -> 13). Make `python3 -m unittest` pass.""",
    files={
        'models.py': '''from dataclasses import dataclass


@dataclass
class Item:
    name: str
    cents: int        # unit price before tax
    taxed: bool = True
''',
        'pricing.py': '''TAX_PERCENT = 10


def tax(cents):
    """Tax on an amount in cents, rounded to the cent."""
    return round(cents * TAX_PERCENT / 100)


def line_price(item, qty):
    base = item.cents * qty
    return base + (tax(base) if item.taxed else 0)
''',
        'invoice.py': '''from pricing import line_price


def lines(order):
    """order: list of (Item, qty). One (name, qty, cents) line per item."""
    return [(item.name, qty, line_price(item, qty)) for item, qty in order]


def total(order):
    return sum(c for _, _, c in lines(order))
''',
        'test_invoice.py': '''import unittest
from models import Item
from invoice import total


class T(unittest.TestCase):
    def test_total(self):
        # pen: 125 cents, tax 12.5 -> 13, line 138; cup: 3 x 300 = 900, tax 90, line 990
        self.assertEqual(total([(Item("pen", 125), 1), (Item("cup", 300), 3)]), 1128)
''',
    },
    hidden='''import unittest
from models import Item
from invoice import total, lines
from pricing import tax


class H(unittest.TestCase):
    def test_round_half_up(self):
        for c in range(0, 5000):
            exact = c * 10
            self.assertEqual(tax(c), exact // 100 + (1 if exact % 100 >= 50 else 0), c)

    def test_invoice(self):
        order = [(Item("pen", 125), 1), (Item("book", 2000, False), 2), (Item("cup", 5), 5), (Item("tag", 45), 1)]
        self.assertEqual(lines(order), [("pen", 1, 138), ("book", 2, 4000), ("cup", 5, 28), ("tag", 1, 50)])
        self.assertEqual(total(order), 4216)
''',
    fix={'pricing.py': lambda s: s.replace(
        'return round(cents * TAX_PERCENT / 100)',
        'exact = cents * TAX_PERCENT\n    return exact // 100 + (1 if exact % 100 >= 50 else 0)')},
)

TASKS['rate-limiter'] = dict(
    area='a sliding-window rate limiter with an injected clock', timeout=LIMIT,
    instruction="""Finish limiter.py. `Limiter(limit, window, clock)` allows at most `limit` calls per key in any sliding window of `window` seconds; `clock()` returns the current time in seconds (a float; tests pass a fake clock).
- `allow(key)`: True and records the call if the key made fewer than `limit` calls in the last `window` seconds (calls exactly `window` seconds old no longer count); otherwise False and records nothing.
- `remaining(key)`: how many more calls the key may make right now.
- `retry_after(key)`: 0 when a call would be allowed now, else the seconds until the oldest counted call drops out.
- Keys are independent. Memory for a key must not grow without bound: drop calls that left the window.
Make `python3 -m unittest` pass.""",
    files={
        'limiter.py': '''class Limiter:
    def __init__(self, limit, window, clock):
        self.limit, self.window, self.clock = limit, window, clock
        self.calls = {}   # key -> times of the calls still in the window
''',
        'test_limiter.py': '''import unittest
from limiter import Limiter


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class T(unittest.TestCase):
    def test_limit(self):
        c = Clock()
        lim = Limiter(2, 10, c)
        self.assertTrue(lim.allow("u"))
        self.assertTrue(lim.allow("u"))
        self.assertFalse(lim.allow("u"))
        c.t = 10.0
        self.assertTrue(lim.allow("u"))
''',
    },
    hidden='''import unittest
from limiter import Limiter


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class H(unittest.TestCase):
    def test_window(self):
        c = Clock(); lim = Limiter(3, 10, c)
        for t in (0, 1, 2):
            c.t = t; self.assertTrue(lim.allow("u"))
        c.t = 5; self.assertFalse(lim.allow("u"))
        self.assertEqual(lim.remaining("u"), 0)
        self.assertEqual(lim.retry_after("u"), 5)
        c.t = 9.99; self.assertFalse(lim.allow("u"))
        c.t = 10; self.assertEqual(lim.remaining("u"), 1); self.assertEqual(lim.retry_after("u"), 0)
        self.assertTrue(lim.allow("u")); self.assertFalse(lim.allow("u"))
        self.assertEqual(lim.retry_after("u"), 1)
        self.assertTrue(lim.allow("v")); self.assertEqual(lim.remaining("v"), 2)

    def test_memory(self):
        c = Clock(); lim = Limiter(2, 1, c)
        for i in range(1000):
            c.t = i * 0.6; lim.allow("k")
        self.assertLessEqual(len(lim.calls["k"]), 2)
''',
    fix={'limiter.py': lambda s: s + '''
    def _live(self, key):
        now = self.clock()
        q = [t for t in self.calls.get(key, []) if now - t < self.window]
        self.calls[key] = q
        return q, now

    def allow(self, key):
        q, now = self._live(key)
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True

    def remaining(self, key):
        return self.limit - len(self._live(key)[0])

    def retry_after(self, key):
        q, now = self._live(key)
        return 0 if len(q) < self.limit else q[0] + self.window - now
'''},
)

TASKS['ledger-split'] = dict(
    area='a feature across three modules', timeout=LIMIT,
    instruction="""A ledger: accounts.py (Account), ledger.py (Ledger.post), report.py (balance lines). Add transfers and a statement:
- `Ledger.transfer(src, dst, cents, memo)`: moves money between two accounts as one entry each (src gets -cents, dst +cents, both with the memo). cents must be > 0 and src must have enough balance, else ValueError and nothing changes. An unknown account name raises KeyError.
- `report.statement(ledger, name)`: the account's entries as lines "<memo>: <+/-amount>" with the amount in euros and two decimals ("salary: +1200.00", "rent: -650.50"), then a last line "balance: <amount>" (no sign when >= 0, "-" when negative).
Keep existing behaviour. Make `python3 -m unittest` pass.""",
    files={
        'accounts.py': '''class Account:
    def __init__(self, name):
        self.name = name
        self.entries = []   # (cents, memo)

    @property
    def balance(self):
        return sum(c for c, _ in self.entries)
''',
        'ledger.py': '''from accounts import Account


class Ledger:
    def __init__(self, names):
        self.accounts = {n: Account(n) for n in names}

    def post(self, name, cents, memo):
        self.accounts[name].entries.append((cents, memo))
''',
        'report.py': '''def euros(cents):
    return f"{cents / 100:.2f}"


def balances(ledger):
    return [f"{a.name}: {euros(a.balance)}" for a in ledger.accounts.values()]
''',
        'test_ledger.py': '''import unittest
from ledger import Ledger
from report import statement


class T(unittest.TestCase):
    def test_transfer(self):
        l = Ledger(["me", "landlord"])
        l.post("me", 120000, "salary")
        l.transfer("me", "landlord", 65050, "rent")
        self.assertEqual(statement(l, "me"), ["salary: +1200.00", "rent: -650.50", "balance: 549.50"])
''',
    },
    hidden='''import unittest
from ledger import Ledger
from report import statement, balances


class H(unittest.TestCase):
    def test_all(self):
        l = Ledger(["a", "b"])
        l.post("a", 1000, "start")
        with self.assertRaises(ValueError):
            l.transfer("a", "b", 1001, "too much")
        with self.assertRaises(ValueError):
            l.transfer("a", "b", 0, "zero")
        with self.assertRaises(KeyError):
            l.transfer("a", "zz", 5, "who")
        with self.assertRaises(KeyError):
            l.transfer("zz", "a", 5, "who")
        self.assertEqual(statement(l, "a"), ["start: +10.00", "balance: 10.00"])
        self.assertEqual(statement(l, "b"), ["balance: 0.00"])
        l.transfer("a", "b", 1000, "all")
        self.assertEqual(statement(l, "b"), ["all: +10.00", "balance: 10.00"])
        l.post("a", -250, "fee")
        self.assertEqual(statement(l, "a"), ["start: +10.00", "all: -10.00", "fee: -2.50", "balance: -2.50"])
        self.assertEqual(balances(l), ["a: -2.50", "b: 10.00"])
''',
    fix={
        'ledger.py': lambda s: s + '''
    def transfer(self, src, dst, cents, memo):
        a, b = self.accounts[src], self.accounts[dst]
        if cents <= 0 or a.balance < cents:
            raise ValueError((src, cents))
        a.entries.append((-cents, memo))
        b.entries.append((cents, memo))
''',
        'report.py': lambda s: s + '''

def statement(ledger, name):
    a = ledger.accounts[name]
    out = [f"{m}: {'+' if c >= 0 else '-'}{euros(abs(c))}" for c, m in a.entries]
    return out + [f"balance: {euros(a.balance)}"]
''',
    },
)

validate = lambda: L3.validate.__globals__.update(TASKS=TASKS) or L3.validate()

if __name__ == '__main__':
    sys.exit(1 if validate() else 0)
