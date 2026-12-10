"""ladder-1m: one-minute agent tasks (2026-12-10, owner: "the loops are too long ... make 1 minute tests, see if it
works, fix issues and iterate. when 1 min is ok, make 2 min test, all the way to 5 min tasks").

A ladder for tuning a harness quickly: ladder-1m tasks are one small change in one short file, with the failing test
in sight; each task stops after 60 s. A run of the five takes ~5 minutes instead of the 2-4 hours of agentic-v1..v4.
Same format and grading as agentic-v1 (hidden tests decide; visible tests guide).

    .venv/bin/python benches/ladder-1m/tasks.py     # validate every task
"""
import importlib.util, sys
from pathlib import Path

_v1 = importlib.util.spec_from_file_location('agentic_v1_tasks', Path(__file__).resolve().parents[1] / 'agentic-v1' / 'tasks.py')
V1 = importlib.util.module_from_spec(_v1)
_v1.loader.exec_module(V1)
write_files, run_hidden, run_visible = V1.write_files, V1.run_hidden, V1.run_visible

LIMIT = 60
TASKS = {}

TASKS['fix-add'] = dict(
    area='one-line bug, failing test in sight', timeout=LIMIT,
    instruction="The test in this folder fails. Fix the bug in calc.py so that `python3 -m unittest` passes. Do not change the test.",
    files={
        'calc.py': 'def add(a, b):\n    """Return the sum of a and b."""\n    return a - b\n',
        'test_calc.py': 'import unittest\nfrom calc import add\n\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n',
    },
    hidden='import unittest\nfrom calc import add\n\n\nclass H(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n        self.assertEqual(add(-4, 1), -3)\n        self.assertEqual(add(0, 0), 0)\n',
    fix={'calc.py': lambda s: s.replace('a - b', 'a + b')},
)

TASKS['fix-even'] = dict(
    area='one-line bug, failing test in sight', timeout=LIMIT,
    instruction="The test in this folder fails. Fix is_even in parity.py so that `python3 -m unittest` passes. Do not change the test.",
    files={
        'parity.py': 'def is_even(n):\n    """True when n is even."""\n    return n % 2 == 1\n',
        'test_parity.py': 'import unittest\nfrom parity import is_even\n\n\nclass T(unittest.TestCase):\n    def test_even(self):\n        self.assertTrue(is_even(4))\n        self.assertFalse(is_even(7))\n',
    },
    hidden='import unittest\nfrom parity import is_even\n\n\nclass H(unittest.TestCase):\n    def test_even(self):\n        for n, want in [(0, True), (4, True), (7, False), (-2, True), (-3, False)]:\n            self.assertEqual(is_even(n), want, n)\n',
    fix={'parity.py': lambda s: s.replace('== 1', '== 0')},
)

TASKS['write-greet'] = dict(
    area='write one small function from a docstring', timeout=LIMIT,
    instruction="Implement greet in greet.py as its docstring says, so that `python3 -m unittest` passes.",
    files={
        'greet.py': 'def greet(name):\n    """Return "Hello, <name>!"; with an empty name, return "Hello, world!"."""\n    raise NotImplementedError\n',
        'test_greet.py': 'import unittest\nfrom greet import greet\n\n\nclass T(unittest.TestCase):\n    def test_name(self):\n        self.assertEqual(greet("Ada"), "Hello, Ada!")\n',
    },
    hidden='import unittest\nfrom greet import greet\n\n\nclass H(unittest.TestCase):\n    def test_name(self):\n        self.assertEqual(greet("Ada"), "Hello, Ada!")\n\n    def test_empty(self):\n        self.assertEqual(greet(""), "Hello, world!")\n',
    fix={'greet.py': lambda s: s.replace('    raise NotImplementedError\n', '    return f"Hello, {name or \'world\'}!"\n')},
)

TASKS['fix-largest'] = dict(
    area='small bug with an edge case the docstring states', timeout=LIMIT,
    instruction="The test in this folder fails. Fix largest in stats.py so it does what its docstring says and `python3 -m unittest` passes. Do not change the test.",
    files={
        'stats.py': 'def largest(xs):\n    """The largest number in xs, or None when xs is empty."""\n    best = 0\n    for x in xs:\n        if x > best:\n            best = x\n    return best\n',
        'test_stats.py': 'import unittest\nfrom stats import largest\n\n\nclass T(unittest.TestCase):\n    def test_negative(self):\n        self.assertEqual(largest([-5, -2, -9]), -2)\n',
    },
    hidden='import unittest\nfrom stats import largest\n\n\nclass H(unittest.TestCase):\n    def test_values(self):\n        self.assertEqual(largest([-5, -2, -9]), -2)\n        self.assertEqual(largest([1, 7, 3]), 7)\n\n    def test_empty(self):\n        self.assertIsNone(largest([]))\n',
    fix={'stats.py': lambda s: s.replace('    best = 0\n    for x in xs:\n        if x > best:', '    best = None\n    for x in xs:\n        if best is None or x > best:')},
)

TASKS['fix-vowels'] = dict(
    area='one-line bug, failing test in sight', timeout=LIMIT,
    instruction="The test in this folder fails. Fix count_vowels in text.py so that `python3 -m unittest` passes. Do not change the test.",
    files={
        'text.py': 'def count_vowels(s):\n    """How many of the letters in s are vowels (a, e, i, o, u), in either case."""\n    return sum(1 for c in s if c in "aeiou")\n',
        'test_text.py': 'import unittest\nfrom text import count_vowels\n\n\nclass T(unittest.TestCase):\n    def test_mixed_case(self):\n        self.assertEqual(count_vowels("Apple"), 2)\n',
    },
    hidden='import unittest\nfrom text import count_vowels\n\n\nclass H(unittest.TestCase):\n    def test_counts(self):\n        self.assertEqual(count_vowels("Apple"), 2)\n        self.assertEqual(count_vowels("AEIOU xyz"), 5)\n        self.assertEqual(count_vowels(""), 0)\n',
    fix={'text.py': lambda s: s.replace('if c in "aeiou"', 'if c.lower() in "aeiou"')},
)

validate = lambda: V1.validate.__globals__.update(TASKS=TASKS) or V1.validate()

if __name__ == '__main__':
    sys.exit(1 if validate() else 0)
