"""ladder-4m: four-minute agent tasks, the fourth rung (2026-12-10, see ladder-1m/tasks.py and benches/ladder.py).
Written when Inkling 2 Mini passed ladder-3m. Each task is a small program with several rules that interact: an
expression evaluator, bookings that must not overlap, an undo stack over a document, a text wrapper with justification,
an inventory with transactions. Each task stops after 240 s.

    .venv/bin/python benches/ladder-4m/tasks.py     # validate every task
"""
import importlib.util, sys
from pathlib import Path

_v1 = importlib.util.spec_from_file_location('agentic_v1_tasks', Path(__file__).resolve().parents[1] / 'agentic-v1' / 'tasks.py')
V1 = importlib.util.module_from_spec(_v1)
_v1.loader.exec_module(V1)
write_files, run_hidden, run_visible = V1.write_files, V1.run_hidden, V1.run_visible
_l3 = importlib.util.spec_from_file_location('ladder_3m_tasks', Path(__file__).resolve().parents[1] / 'ladder-3m' / 'tasks.py')
L3 = importlib.util.module_from_spec(_l3)
_l3.loader.exec_module(L3)

LIMIT = 240
TASKS = {}

TASKS['calc'] = dict(
    area='an expression evaluator from a written grammar', timeout=LIMIT,
    instruction="""Implement `evaluate(text)` in calc.py: it evaluates an arithmetic expression and returns a number.
- Numbers: integers and decimals ("3", "2.5"). Operators: + - * / with the usual precedence, left to right; parentheses; unary minus ("-3", "-(2+1)", "2*-3").
- Spaces anywhere are ignored. Division always gives a float; integer results of + - * stay int.
- Errors raise ValueError: empty input, unknown characters, unbalanced parentheses, a missing operand ("2+", "*3"), division by zero.
Do not use eval or exec. Make `python3 -m unittest` pass.""",
    files={
        'calc.py': 'def evaluate(text):\n    """Value of an arithmetic expression (see the task)."""\n    raise NotImplementedError\n',
        'test_calc.py': '''import unittest
from calc import evaluate


class T(unittest.TestCase):
    def test_precedence(self):
        self.assertEqual(evaluate("2 + 3 * 4"), 14)
        self.assertEqual(evaluate("(2 + 3) * 4"), 20)

    def test_errors(self):
        with self.assertRaises(ValueError):
            evaluate("2 +")
''',
    },
    hidden='''import unittest, pathlib
from calc import evaluate


class H(unittest.TestCase):
    def test_values(self):
        for text, want in [("2 + 3 * 4", 14), ("(2+3)*4", 20), ("10 - 4 - 3", 3), ("8 / 4 / 2", 1.0), ("-3", -3),
                           ("-(2+1)", -3), ("2*-3", -6), ("2.5 * 2", 5.0), ("  7 ", 7), ("((1))", 1)]:
            self.assertEqual(evaluate(text), want, text)
        self.assertIsInstance(evaluate("6/3"), float)
        self.assertIsInstance(evaluate("2*3"), int)

    def test_errors(self):
        for text in ["", "2+", "*3", "(1+2", "1+2)", "1/0", "2 $ 3", "()"]:
            with self.assertRaises(ValueError, msg=text):
                evaluate(text)

    def test_no_eval(self):
        src = pathlib.Path("calc.py").read_text()
        self.assertNotIn("eval(", src.replace("evaluate(", "").replace("_eval(", ""))
        self.assertNotIn("exec(", src)
''',
    fix={'calc.py': lambda s: r'''import re

TOKEN = re.compile(r"\s*(?:(\d+\.\d+|\d+)|(.))")


def evaluate(text):
    toks = []
    for num, op in TOKEN.findall(text):
        if num:
            toks.append(float(num) if "." in num else int(num))
        elif op.strip():
            if op not in "+-*/()":
                raise ValueError(op)
            toks.append(op)
    if not toks:
        raise ValueError("empty")
    pos = 0

    def peek():
        return toks[pos] if pos < len(toks) else None

    def take():
        nonlocal pos
        if pos >= len(toks):
            raise ValueError("missing operand")
        pos += 1
        return toks[pos - 1]

    def expr():
        v = term()
        while peek() in ("+", "-"):
            v = v + term() if take() == "+" else v - term()
        return v

    def term():
        v = unary()
        while peek() in ("*", "/"):
            if take() == "*":
                v = v * unary()
            else:
                d = unary()
                if d == 0:
                    raise ValueError("division by zero")
                v = v / d
        return v

    def unary():
        if peek() == "-":
            take()
            return -unary()
        t = take()
        if t == "(":
            v = expr()
            if take() != ")":
                raise ValueError("unbalanced")
            return v
        if isinstance(t, str):
            raise ValueError(t)
        return t

    v = expr()
    if pos != len(toks):
        raise ValueError("unbalanced")
    return v
'''},
)

TASKS['bookings'] = dict(
    area='bookings that must not overlap', timeout=LIMIT,
    instruction="""Finish the Calendar class in rooms.py. Times are minutes since midnight (ints); a booking is [start, end) (end not included).
- `book(room, start, end, who)`: returns a booking id (1, 2, 3, ... in order across all rooms). Raises ValueError when start >= end, when the time is outside 0..1440, or when it overlaps another booking of the same room (touching is fine: 60-120 then 120-180).
- `cancel(booking_id)`: removes it; an unknown id raises KeyError.
- `free(room, start, end)`: the free [start, end) gaps of that room inside the window, as a sorted list of (start, end) tuples.
- `bookings_of(who)`: that person's bookings as (room, start, end) tuples sorted by start then room.
Make `python3 -m unittest` pass.""",
    files={
        'rooms.py': '''class Calendar:
    def __init__(self):
        self.bookings = {}  # id -> (room, start, end, who)

    def book(self, room, start, end, who):
        raise NotImplementedError
''',
        'test_rooms.py': '''import unittest
from rooms import Calendar


class T(unittest.TestCase):
    def test_book_and_free(self):
        c = Calendar()
        self.assertEqual(c.book("A", 60, 120, "ann"), 1)
        self.assertEqual(c.book("A", 120, 180, "bob"), 2)
        with self.assertRaises(ValueError):
            c.book("A", 100, 130, "cat")
        self.assertEqual(c.free("A", 0, 240), [(0, 60), (180, 240)])
''',
    },
    hidden='''import unittest
from rooms import Calendar


class H(unittest.TestCase):
    def test_all(self):
        c = Calendar()
        a = c.book("A", 60, 120, "ann"); b = c.book("B", 60, 120, "ann"); x = c.book("A", 120, 180, "bob")
        self.assertEqual((a, b, x), (1, 2, 3))
        for bad in [("A", 100, 130), ("A", 30, 61), ("A", 90, 90), ("A", 200, 100), ("A", -5, 10), ("A", 1400, 1441)]:
            with self.assertRaises(ValueError, msg=bad):
                c.book(*bad, "z")
        self.assertEqual(c.free("A", 0, 240), [(0, 60), (180, 240)])
        self.assertEqual(c.free("A", 90, 150), [])
        self.assertEqual(c.free("C", 10, 20), [(10, 20)])
        self.assertEqual(c.bookings_of("ann"), [("A", 60, 120), ("B", 60, 120)])
        c.cancel(a)
        self.assertEqual(c.free("A", 0, 240), [(0, 120), (180, 240)])
        self.assertEqual(c.book("A", 30, 90, "dan"), 4)
        with self.assertRaises(KeyError):
            c.cancel(99)
''',
    fix={'rooms.py': lambda s: '''class Calendar:
    def __init__(self):
        self.bookings = {}
        self.next_id = 1

    def book(self, room, start, end, who):
        if not (0 <= start < end <= 1440):
            raise ValueError((start, end))
        for r, s, e, _ in self.bookings.values():
            if r == room and s < end and start < e:
                raise ValueError("overlap")
        i = self.next_id
        self.next_id += 1
        self.bookings[i] = (room, start, end, who)
        return i

    def cancel(self, booking_id):
        del self.bookings[booking_id]

    def free(self, room, start, end):
        out, t = [], start
        for s, e in sorted((s, e) for r, s, e, _ in self.bookings.values() if r == room):
            if e <= t or s >= end:
                continue
            if s > t:
                out.append((t, s))
            t = max(t, e)
        if t < end:
            out.append((t, end))
        return out

    def bookings_of(self, who):
        return sorted(((r, s, e) for r, s, e, w in self.bookings.values() if w == who), key=lambda b: (b[1], b[0]))
'''},
)

TASKS['undo-editor'] = dict(
    area='an undo/redo history over a document', timeout=LIMIT,
    instruction="""Finish the Editor class in editor.py (a one-line text document):
- `insert(pos, text)` and `delete(pos, length)` change `editor.text`; a position outside 0..len(text) (or a delete running past the end) raises IndexError and changes nothing.
- `undo()` reverts the last change still applied and `redo()` re-applies the last undone one; each returns True, or False when there is nothing to undo / redo.
- A new insert or delete after an undo clears the redo history.
Make `python3 -m unittest` pass.""",
    files={
        'editor.py': '''class Editor:
    def __init__(self, text=""):
        self.text = text

    def insert(self, pos, text):
        self.text = self.text[:pos] + text + self.text[pos:]

    def delete(self, pos, length):
        self.text = self.text[:pos] + self.text[pos + length:]
''',
        'test_editor.py': '''import unittest
from editor import Editor


class T(unittest.TestCase):
    def test_undo_redo(self):
        e = Editor("hello")
        e.insert(5, " world")
        e.delete(0, 1)
        self.assertEqual(e.text, "ello world")
        self.assertTrue(e.undo())
        self.assertEqual(e.text, "hello world")
        self.assertTrue(e.redo())
        self.assertEqual(e.text, "ello world")
''',
    },
    hidden='''import unittest
from editor import Editor


class H(unittest.TestCase):
    def test_history(self):
        e = Editor("abc")
        self.assertFalse(e.undo()); self.assertFalse(e.redo())
        e.insert(3, "def"); e.delete(1, 2); e.insert(0, "X")
        self.assertEqual(e.text, "Xadef")
        self.assertTrue(e.undo()); self.assertTrue(e.undo())
        self.assertEqual(e.text, "abcdef")
        e.insert(6, "!")                     # clears redo
        self.assertFalse(e.redo())
        self.assertEqual(e.text, "abcdef!")
        self.assertTrue(e.undo()); self.assertTrue(e.undo())
        self.assertEqual(e.text, "abc")
        self.assertFalse(e.undo())

    def test_bad_positions(self):
        e = Editor("abc")
        for f in (lambda: e.insert(4, "x"), lambda: e.insert(-1, "x"), lambda: e.delete(2, 5), lambda: e.delete(-1, 1)):
            with self.assertRaises(IndexError):
                f()
        self.assertEqual(e.text, "abc")
        self.assertFalse(e.undo())
''',
    fix={'editor.py': lambda s: '''class Editor:
    def __init__(self, text=""):
        self.text = text
        self.done, self.undone = [], []

    def _apply(self, op, pos, s):
        if op == "ins":
            self.text = self.text[:pos] + s + self.text[pos:]
        else:
            self.text = self.text[:pos] + self.text[pos + len(s):]

    def insert(self, pos, text):
        if not 0 <= pos <= len(self.text):
            raise IndexError(pos)
        self._apply("ins", pos, text)
        self.done.append(("ins", pos, text)); self.undone.clear()

    def delete(self, pos, length):
        if pos < 0 or length < 0 or pos + length > len(self.text):
            raise IndexError(pos)
        s = self.text[pos:pos + length]
        self._apply("del", pos, s)
        self.done.append(("del", pos, s)); self.undone.clear()

    def undo(self):
        if not self.done:
            return False
        op, pos, s = self.done.pop()
        self._apply("del" if op == "ins" else "ins", pos, s)
        self.undone.append((op, pos, s))
        return True

    def redo(self):
        if not self.undone:
            return False
        op, pos, s = self.undone.pop()
        self._apply(op, pos, s)
        self.done.append((op, pos, s))
        return True
'''},
)

TASKS['justify'] = dict(
    area='text wrapping with justification rules', timeout=LIMIT,
    instruction="""Implement `justify(text, width)` in wrap.py: it returns a list of lines.
- Words are split on any whitespace. Fill each line greedily with as many words as fit (words separated by at least one space).
- Every line except the last is exactly `width` characters: extra spaces are spread between words, the leftmost gaps getting one more when they do not divide evenly. A line with a single word is padded with spaces on the right.
- The last line is left-aligned (single spaces) and not padded.
- A word longer than `width` raises ValueError; empty text gives [].
Make `python3 -m unittest` pass.""",
    files={
        'wrap.py': 'def justify(text, width):\n    """Fully justified lines (see the task)."""\n    raise NotImplementedError\n',
        'test_wrap.py': '''import unittest
from wrap import justify


class T(unittest.TestCase):
    def test_example(self):
        self.assertEqual(justify("This is an example of text justification.", 16),
                         ["This    is    an", "example  of text", "justification."])
''',
    },
    hidden='''import unittest
from wrap import justify


class H(unittest.TestCase):
    def test_all(self):
        self.assertEqual(justify("This is an example of text justification.", 16),
                         ["This    is    an", "example  of text", "justification."])
        self.assertEqual(justify("What must be acknowledgment shall be", 16),
                         ["What   must   be", "acknowledgment  ", "shall be"])
        self.assertEqual(justify("a b c d e", 3), ["a b", "c d", "e"])
        self.assertEqual(justify("  one\\ttwo  ", 10), ["one two"])
        self.assertEqual(justify("", 5), [])
        with self.assertRaises(ValueError):
            justify("short enormousword", 8)
''',
    fix={'wrap.py': lambda s: '''def justify(text, width):
    words = text.split()
    if any(len(w) > width for w in words):
        raise ValueError("word too long")
    lines, cur = [], []
    for w in words:
        if cur and len(" ".join(cur + [w])) > width:
            lines.append(cur); cur = []
        cur.append(w)
    out = []
    for line in lines:
        if len(line) == 1:
            out.append(line[0].ljust(width)); continue
        gaps, spaces = len(line) - 1, width - sum(map(len, line))
        s = ""
        for i, w in enumerate(line[:-1]):
            s += w + " " * (spaces // gaps + (1 if i < spaces % gaps else 0))
        out.append(s + line[-1])
    if cur:
        out.append(" ".join(cur))
    return out
'''},
)

TASKS['stock-transactions'] = dict(
    area='an inventory with all-or-nothing transactions', timeout=LIMIT,
    instruction="""stock.py has a Stock class. Add `apply(changes)`: changes is a list of (sku, delta) pairs applied as one transaction:
- If any change would make a quantity negative, or names an unknown sku with a negative delta, nothing is applied and ValueError is raised (the message names the first bad sku).
- A positive delta for an unknown sku adds it.
- Changes are applied in order, and a sku's running total must never go below 0 at any step: with 3 "a" in stock, ("a", -3) then ("a", 1) is fine (ends at 1), but ("a", -4) then ("a", 5) is refused.
- On success, `history` gets one entry: the list of changes as given. Return the new quantities of the skus touched, as a dict.
Make `python3 -m unittest` pass.""",
    files={
        'stock.py': '''class Stock:
    def __init__(self, quantities=None):
        self.qty = dict(quantities or {})
        self.history = []
''',
        'test_stock.py': '''import unittest
from stock import Stock


class T(unittest.TestCase):
    def test_all_or_nothing(self):
        s = Stock({"a": 5, "b": 1})
        self.assertEqual(s.apply([("a", -2), ("c", 4)]), {"a": 3, "c": 4})
        with self.assertRaisesRegex(ValueError, "b"):
            s.apply([("a", -1), ("b", -2)])
        self.assertEqual(s.qty, {"a": 3, "b": 1, "c": 4})
''',
    },
    hidden='''import unittest
from stock import Stock


class H(unittest.TestCase):
    def test_rules(self):
        s = Stock({"a": 5, "b": 1})
        self.assertEqual(s.apply([("a", -2), ("c", 4)]), {"a": 3, "c": 4})
        with self.assertRaisesRegex(ValueError, "b"):
            s.apply([("a", -1), ("b", -2)])
        with self.assertRaisesRegex(ValueError, "z"):
            s.apply([("z", -1)])
        with self.assertRaisesRegex(ValueError, "a"):
            s.apply([("a", -4), ("a", 5)])          # running total goes below 0
        self.assertEqual(s.apply([("a", -3), ("a", 1)]), {"a": 1})
        self.assertEqual(s.qty, {"a": 1, "b": 1, "c": 4})
        self.assertEqual(s.history, [[("a", -2), ("c", 4)], [("a", -3), ("a", 1)]])
''',
    fix={'stock.py': lambda s: s + '''
    def apply(self, changes):
        new = {}
        for sku, delta in changes:
            have = new.get(sku, self.qty.get(sku))
            if have is None:
                if delta < 0:
                    raise ValueError(sku)
                have = 0
            if have + delta < 0:
                raise ValueError(sku)
            new[sku] = have + delta
        self.qty.update(new)
        self.history.append(list(changes))
        return new
'''},
)

validate = lambda: L3.validate.__globals__.update(TASKS=TASKS) or L3.validate()

if __name__ == '__main__':
    sys.exit(1 if validate() else 0)
