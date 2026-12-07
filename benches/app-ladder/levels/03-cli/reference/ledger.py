"""Pure ledger logic: parsing, validation, formatting, reports. No I/O here; money is integer cents."""
import csv
import io
import re
from datetime import date

CSV_HEADER = ['date', 'amount', 'category', 'note']
AMOUNT_RE = re.compile(r'^(\d+)(?:\.(\d{1,2}))?$')
CATEGORY_RE = re.compile(r'^[a-z0-9_-]{1,20}$')
MONTH_RE = re.compile(r'^(\d{4})-(\d{2})$')
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


class Invalid(ValueError):
    """Bad user input: exit 2."""


class Missing(LookupError):
    """Something that does not exist: exit 1."""


def empty_ledger():
    return {'next_id': 1, 'expenses': [], 'budgets': {}}


# ---- parsing (each returns the clean value or raises Invalid with the exact message)

def parse_amount(text):
    m = AMOUNT_RE.match(text or '')
    if not m:
        raise Invalid(f'invalid amount: {text}')
    c = int(m[1]) * 100 + int((m[2] or '0').ljust(2, '0'))
    if c <= 0:
        raise Invalid(f'invalid amount: {text}')
    return c


def parse_category(text):
    c = (text or '').lower()
    if not CATEGORY_RE.match(c):
        raise Invalid(f'invalid category: {text}')
    return c


def parse_date(text):
    try:
        if not DATE_RE.match(text or ''):
            raise ValueError
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise Invalid(f'invalid date: {text}') from None


def parse_month(text):
    m = MONTH_RE.match(text or '')
    if not m or not 1 <= int(m[2]) <= 12:
        raise Invalid(f'invalid month: {text}')
    return text


def parse_note(text):
    return ' '.join((text or '').splitlines())


def money(c):
    return f'{c // 100}.{c % 100:02d}'


# ---- ledger changes (return a new ledger)

def add(ledger, amount, category, note, day):
    e = dict(id=ledger['next_id'], date=day, amount=amount, category=category, note=note)
    return dict(ledger, next_id=ledger['next_id'] + 1, expenses=ledger['expenses'] + [e])


def find(ledger, eid):
    for e in ledger['expenses']:
        if str(e['id']) == str(eid):
            return e
    raise Missing(f'no expense {eid}')


def delete(ledger, eid):
    e = find(ledger, eid)
    return dict(ledger, expenses=[x for x in ledger['expenses'] if x is not e])


def edit(ledger, eid, **changes):
    e = find(ledger, eid)
    new = dict(e, **{k: v for k, v in changes.items() if v is not None})
    return dict(ledger, expenses=[new if x is e else x for x in ledger['expenses']])


def set_budget(ledger, category, amount):
    return dict(ledger, budgets=dict(ledger['budgets'], **{category: amount}))


# ---- queries and formatting

def select(expenses, month=None, category=None):
    out = [e for e in expenses if (not month or e['date'][:7] == month) and (not category or e['category'] == category)]
    return sorted(out, key=lambda e: (e['date'], e['id']))


def _row(i, d, c, a, n):
    return f'{i:>4}  {d:<10}  {c:<12}  {a:>10}  {n}'.rstrip()


def list_lines(expenses):
    if not expenses:
        return ['no expenses']
    return ([_row('ID', 'DATE', 'CATEGORY', 'AMOUNT', 'NOTE')]
            + [_row(e['id'], e['date'], e['category'], money(e['amount']), e['note']) for e in expenses]
            + [f"total {money(sum(e['amount'] for e in expenses))}"])


def report(ledger, month):
    totals = {}
    for e in select(ledger['expenses'], month):
        t, n = totals.get(e['category'], (0, 0))
        totals[e['category']] = (t + e['amount'], n + 1)
    cats = []
    for c, (t, n) in sorted(totals.items(), key=lambda kv: (-kv[1][0], kv[0])):
        b = ledger['budgets'].get(c)
        cats.append(dict(category=c, total_cents=t, count=n, budget_cents=b, over=b is not None and t > b))
    return dict(month=month, total_cents=sum(c['total_cents'] for c in cats), categories=cats)


def _line(name, c):
    return f'{name:<12}  {money(c):>10}'


def report_lines(rep):
    lines = [f"report {rep['month']}"]
    for c in rep['categories']:
        lines.append(_line(c['category'], c['total_cents']) + (f"  OVER {money(c['budget_cents'])}" if c['over'] else ''))
    return lines + [_line('total', rep['total_cents'])]


def budget_lines(ledger):
    return [_line(c, a) for c, a in sorted(ledger['budgets'].items())] or ['no budgets']


def export_csv(expenses):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator='\n')
    w.writerow(CSV_HEADER)
    for e in expenses:
        w.writerow([e['date'], money(e['amount']), e['category'], e['note']])
    return buf.getvalue()


def parse_csv(text):
    """-> (rows, errors): rows as (amount, category, note, date); errors as 'line N: reason'."""
    lines = text.splitlines()
    errors, rows = [], []
    if not lines or next(csv.reader([lines[0]]), None) != CSV_HEADER:
        errors.append(f"line 1: the header must be {','.join(CSV_HEADER)}")
    for n, line in enumerate(lines[1:], start=2):
        if not line.strip():
            continue
        fields = next(csv.reader([line]))
        if len(fields) != 4:
            errors.append(f'line {n}: expected 4 fields, got {len(fields)}')
            continue
        d, a, c, note = fields
        try:
            rows.append((parse_amount(a), parse_category(c), parse_note(note), parse_date(d)))
        except Invalid as e:
            errors.append(f'line {n}: {e}')
    return rows, errors
