"""ladder-2m: two-minute agent tasks, the second rung after ladder-1m (2026-12-10, see ladder-1m/tasks.py).
A little more per task than ladder-1m: two bugs in one file, a small feature from a spec, a short parser, a fix across
two files, a tie-break rule. Each task stops after 120 s.

    .venv/bin/python benches/ladder-2m/tasks.py     # validate every task
"""
import importlib.util, sys
from pathlib import Path

_v1 = importlib.util.spec_from_file_location('agentic_v1_tasks', Path(__file__).resolve().parents[1] / 'agentic-v1' / 'tasks.py')
V1 = importlib.util.module_from_spec(_v1)
_v1.loader.exec_module(V1)
write_files, run_hidden, run_visible = V1.write_files, V1.run_hidden, V1.run_visible

LIMIT = 120
TASKS = {}

TASKS['cart-two-bugs'] = dict(
    area='two bugs in one file, tests in sight', timeout=LIMIT,
    instruction="The tests in this folder fail. Fix the bugs in cart.py so that `python3 -m unittest` passes. Do not change the tests.",
    files={
        'cart.py': '''class Cart:
    def __init__(self):
        self.lines = []  # (name, unit_price_cents, quantity)

    def add(self, name, unit_price_cents, quantity=1):
        self.lines.append((name, unit_price_cents, quantity))

    def total_cents(self):
        return sum(price for _, price, qty in self.lines)

    def with_coupon(self, percent):
        """Total after a percent discount, rounded down to a whole cent."""
        return self.total_cents() * percent // 100
''',
        'test_cart.py': '''import unittest
from cart import Cart


class T(unittest.TestCase):
    def setUp(self):
        self.c = Cart()
        self.c.add("pen", 150, 2)
        self.c.add("pad", 300)

    def test_total(self):
        self.assertEqual(self.c.total_cents(), 600)

    def test_coupon(self):
        self.assertEqual(self.c.with_coupon(10), 540)
''',
    },
    hidden='''import unittest
from cart import Cart


class H(unittest.TestCase):
    def test_all(self):
        c = Cart()
        self.assertEqual(c.total_cents(), 0)
        c.add("pen", 150, 2); c.add("pad", 300); c.add("ink", 99, 3)
        self.assertEqual(c.total_cents(), 897)
        self.assertEqual(c.with_coupon(10), 807)
        self.assertEqual(c.with_coupon(0), 897)
''',
    fix={'cart.py': lambda s: s.replace('sum(price for _, price, qty', 'sum(price * qty for _, price, qty').replace('* percent // 100', '* (100 - percent) // 100')},
)

TASKS['stack-feature'] = dict(
    area='small feature from a written spec', timeout=LIMIT,
    instruction="""Add to the Stack class in stack.py:
- `size()`: the number of items.
- `pop()` and `peek()` on an empty stack raise IndexError("empty stack") (they now fail with another error).
Make `python3 -m unittest` pass.""",
    files={
        'stack.py': '''class Stack:
    def __init__(self):
        self._items = []

    def push(self, x):
        self._items.append(x)

    def pop(self):
        return self._items.pop()

    def peek(self):
        return self._items[-1]
''',
        'test_stack.py': '''import unittest
from stack import Stack


class T(unittest.TestCase):
    def test_size(self):
        s = Stack(); s.push(1); s.push(2)
        self.assertEqual(s.size(), 2)

    def test_empty_pop(self):
        with self.assertRaisesRegex(IndexError, "empty stack"):
            Stack().pop()
''',
    },
    hidden='''import unittest
from stack import Stack


class H(unittest.TestCase):
    def test_all(self):
        s = Stack()
        self.assertEqual(s.size(), 0)
        s.push("a"); s.push("b")
        self.assertEqual(s.size(), 2)
        self.assertEqual(s.peek(), "b")
        self.assertEqual(s.pop(), "b")
        self.assertEqual(s.size(), 1)

    def test_empty(self):
        for f in ("pop", "peek"):
            with self.assertRaisesRegex(IndexError, "empty stack"):
                getattr(Stack(), f)()
''',
    fix={'stack.py': lambda s: s.replace('''    def pop(self):
        return self._items.pop()

    def peek(self):
        return self._items[-1]
''', '''    def size(self):
        return len(self._items)

    def pop(self):
        if not self._items:
            raise IndexError("empty stack")
        return self._items.pop()

    def peek(self):
        if not self._items:
            raise IndexError("empty stack")
        return self._items[-1]
''')},
)

TASKS['parse-duration'] = dict(
    area='short parser from a written spec', timeout=LIMIT,
    instruction="""Implement `parse_duration(text)` in duration.py: it returns the number of seconds in strings like "1h30m", "45s", "2m5s", "1h".
Units are h, m and s, each used at most once, in that order. Anything else (empty string, unknown unit, a number with no unit) raises ValueError.
Make `python3 -m unittest` pass.""",
    files={
        'duration.py': 'def parse_duration(text):\n    """Seconds in a duration like "1h30m" (see the task)."""\n    raise NotImplementedError\n',
        'test_duration.py': '''import unittest
from duration import parse_duration


class T(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(parse_duration("1h30m"), 5400)
        self.assertEqual(parse_duration("45s"), 45)
''',
    },
    hidden='''import unittest
from duration import parse_duration


class H(unittest.TestCase):
    def test_values(self):
        for text, want in [("1h30m", 5400), ("45s", 45), ("2m5s", 125), ("1h", 3600), ("1h0m1s", 3601)]:
            self.assertEqual(parse_duration(text), want, text)

    def test_bad(self):
        for text in ["", "10", "5x", "h", "1m1h"]:
            with self.assertRaises(ValueError, msg=text):
                parse_duration(text)
''',
    fix={'duration.py': lambda s: s.replace('    raise NotImplementedError\n', '''    import re
    m = re.fullmatch(r"(?:(\\d+)h)?(?:(\\d+)m)?(?:(\\d+)s)?", text)
    if not text or not m:
        raise ValueError(text)
    h, mi, s = (int(g or 0) for g in m.groups())
    return h * 3600 + mi * 60 + s
''')},
)

TASKS['slug-two-files'] = dict(
    area='bug in a helper used by another file', timeout=LIMIT,
    instruction="The test in this folder fails. Find the bug (report.py uses util.py) and fix it so that `python3 -m unittest` passes. Do not change the test.",
    files={
        'util.py': '''def slugify(title):
    """Lowercase words joined by single hyphens: "Hello  World!" -> "hello-world"."""
    keep = "".join(c for c in title.lower() if c.isalnum() or c == " ")
    return keep.replace(" ", "-")
''',
        'report.py': '''from util import slugify


def file_name(title):
    return slugify(title) + ".md"
''',
        'test_report.py': '''import unittest
from report import file_name


class T(unittest.TestCase):
    def test_name(self):
        self.assertEqual(file_name("Sales  Report: Q3!"), "sales-report-q3.md")
''',
    },
    hidden='''import unittest
from report import file_name
from util import slugify


class H(unittest.TestCase):
    def test_all(self):
        self.assertEqual(file_name("Sales  Report: Q3!"), "sales-report-q3.md")
        self.assertEqual(slugify("  Hello   World  "), "hello-world")
        self.assertEqual(slugify("a"), "a")
''',
    fix={'util.py': lambda s: s.replace('return keep.replace(" ", "-")', 'return "-".join(keep.split())')},
)

TASKS['top-word'] = dict(
    area='counting with a tie-break rule', timeout=LIMIT,
    instruction="""`top_word(text)` in words.py should return the most common word, ignoring case and punctuation (words are runs of letters).
On a tie, return the word that comes first alphabetically. Empty text returns None. Fix it so `python3 -m unittest` passes.""",
    files={
        'words.py': '''def top_word(text):
    counts = {}
    for w in text.split():
        counts[w] = counts.get(w, 0) + 1
    return max(counts, key=counts.get)
''',
        'test_words.py': '''import unittest
from words import top_word


class T(unittest.TestCase):
    def test_case_and_punctuation(self):
        self.assertEqual(top_word("The cat. the dog!"), "the")
''',
    },
    hidden='''import unittest
from words import top_word


class H(unittest.TestCase):
    def test_all(self):
        self.assertEqual(top_word("The cat. the dog!"), "the")
        self.assertEqual(top_word("b a b a"), "a")
        self.assertEqual(top_word("Zed, zed; apple"), "zed")
        self.assertIsNone(top_word(""))
        self.assertIsNone(top_word("... !!"))
''',
    fix={'words.py': lambda s: '''import re


def top_word(text):
    counts = {}
    for w in re.findall(r"[a-z]+", text.lower()):
        counts[w] = counts.get(w, 0) + 1
    if not counts:
        return None
    return min(counts, key=lambda w: (-counts[w], w))
'''},
)

validate = lambda: V1.validate.__globals__.update(TASKS=TASKS) or V1.validate()

if __name__ == '__main__':
    sys.exit(1 if validate() else 0)
