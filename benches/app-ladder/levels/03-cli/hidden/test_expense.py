"""Hidden tests for level 03-cli: the `expense` ledger CLI (contract in spec.md)."""
import json
import tempfile
from pathlib import Path

from ladder_test import *

HEADER = '  ID  DATE        CATEGORY          AMOUNT  NOTE'


def row(i, d, c, a, n=''):
    return f'{i:>4}  {d:<10}  {c:<12}  {a:>10}  {n}'.rstrip()


def line(name, a):
    return f'{name:<12}  {a:>10}'


class Ledger(unittest.TestCase):
    """Each test gets an empty ledger file (not created yet) and its own working folder."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.work = self.dir / 'work'
        self.data = self.dir / 'ledger.data'
        self.cli = Cli('expense', self.work, EXPENSE_FILE=self.data)

    def ok(self, *args):
        r = self.cli(*args)
        self.assertEqual(r.returncode, 0, f'expense {" ".join(map(str, args))}: exit {r.returncode}\n{r.stdout}\n{r.stderr}')
        return r

    def lines(self, *args):
        return [x.rstrip() for x in self.ok(*args).stdout.rstrip('\n').split('\n')]

    def fails(self, code, *args):
        r = self.cli(*args)
        self.assertEqual(r.returncode, code, f'expense {" ".join(map(str, args))}: wanted exit {code}\n{r.stdout}\n{r.stderr}')
        self.assertEqual(r.stdout.strip(), '', 'an error prints nothing to stdout')
        return r

    def seed(self):
        """A small November and one December expense: ids 1-6."""
        self.ok('add', '12.50', 'food', '--note', 'lunch', '--date', '2026-11-03')
        self.ok('add', '800', 'rent', '--note', 'november', '--date', '2026-11-04')
        self.ok('add', '2.4', 'transport', '--date', '2026-11-03')
        self.ok('add', '22.75', 'food', '--date', '2026-11-09')
        self.ok('add', '32.85', 'transport', '--date', '2026-11-10')
        self.ok('add', '9.99', 'food', '--note', 'december', '--date', '2026-12-01')

    def csv_file(self, name, text):
        self.work.mkdir(parents=True, exist_ok=True)
        (self.work / name).write_text(text)
        return name


class M1AddList(Ledger):
    def test_m1_add_prints_ids(self):
        self.assertEqual(self.lines('add', '12.50', 'food', '--note', 'lunch', '--date', '2026-11-03'), ['added 1'])
        self.assertEqual(self.lines('add', '3', 'Transport', '--date', '2026-11-04'), ['added 2'])
        self.assertEqual(self.lines('add', '0.99', 'food', '--date', '2026-11-05'), ['added 3'])
        self.assertTrue(self.data.exists(), 'the ledger is written to $EXPENSE_FILE')

    def test_m1_list_table(self):
        self.ok('add', '12.50', 'food', '--note', 'lunch', '--date', '2026-11-03')
        self.ok('add', '--date', '2026-11-04', '800', 'rent', '--note', 'november')   # options first is allowed
        self.ok('add', '2.4', 'Transport', '--date', '2026-11-03')
        self.assertEqual(self.lines('list'), [
            HEADER,
            row(1, '2026-11-03', 'food', '12.50', 'lunch'),
            row(3, '2026-11-03', 'transport', '2.40'),
            row(2, '2026-11-04', 'rent', '800.00', 'november'),
            'total 814.90'])

    def test_m1_list_filters(self):
        self.seed()
        self.assertEqual(self.lines('list', '--month', '2026-12'),
                         [HEADER, row(6, '2026-12-01', 'food', '9.99', 'december'), 'total 9.99'])
        self.assertEqual(self.lines('list', '--category', 'food', '--month', '2026-11'),
                         [HEADER, row(1, '2026-11-03', 'food', '12.50', 'lunch'), row(4, '2026-11-09', 'food', '22.75'),
                          'total 35.25'])
        self.assertEqual(self.lines('list', '--month', '2025-01'), ['no expenses'])

    def test_m1_empty_ledger(self):
        self.assertEqual(self.lines('list'), ['no expenses'])
        self.assertEqual(self.lines('list', '--category', 'food'), ['no expenses'])
        self.assertEqual(self.lines('add', '1', 'food', '--date', '2026-01-01'), ['added 1'])
        self.assertEqual(self.lines('list', '--category', 'rent'), ['no expenses'])

    def test_m1_bad_amount_exit_2(self):
        for bad in ('abc', '12.345', '0', '1,000', '1e3'):
            r = self.fails(2, 'add', bad, 'food', '--date', '2026-11-03')
            self.assertIn(f'error: invalid amount: {bad}', r.stderr)
        self.assertEqual(self.lines('list'), ['no expenses'], 'a failed add adds nothing')

    def test_m1_bad_date_and_category(self):
        r = self.fails(2, 'add', '5', 'food', '--date', '2026-02-30')
        self.assertIn('error: invalid date: 2026-02-30', r.stderr)
        r = self.fails(2, 'add', '5', 'eating out', '--date', '2026-02-03')
        self.assertIn('error: invalid category: eating out', r.stderr)
        self.fails(2, 'add', '5')
        self.assertEqual(self.lines('add', '5', 'food', '--date', '2026-02-28'), ['added 1'])


class M2Report(Ledger):
    def test_m2_report_text(self):
        self.seed()
        self.assertEqual(self.lines('report', '--month', '2026-11'), [
            'report 2026-11', line('rent', '800.00'), line('food', '35.25'), line('transport', '35.25'), line('total', '870.50')])

    def test_m2_sorted_by_amount_then_name(self):
        for amt, cat in (('5', 'zoo'), ('7.5', 'books'), ('5.00', 'art'), ('2.5', 'zoo'), ('0.01', 'misc')):
            self.ok('add', amt, cat, '--date', '2026-03-15')
        self.assertEqual(self.lines('report', '--month', '2026-03'), [
            'report 2026-03', line('books', '7.50'), line('zoo', '7.50'), line('art', '5.00'), line('misc', '0.01'),
            line('total', '20.01')])

    def test_m2_exact_cents(self):
        for _ in range(10):
            self.ok('add', '0.10', 'coffee', '--date', '2026-05-02')
        self.ok('add', '0.2', 'coffee', '--date', '2026-05-31')
        self.ok('add', '1234567.89', 'house', '--date', '2026-05-01')
        self.ok('add', '1', 'house', '--date', '2026-06-01')
        rep = json.loads(self.ok('report', '--month', '2026-05', '--json').stdout)
        self.assertEqual(rep['total_cents'], 123456789 + 120)
        self.assertEqual([(c['category'], c['total_cents'], c['count']) for c in rep['categories']],
                         [('house', 123456789, 1), ('coffee', 120, 11)])
        self.assertIn(line('coffee', '1.20'), self.lines('report', '--month', '2026-05'))

    def test_m2_json(self):
        self.seed()
        rep = json.loads(self.ok('report', '--month', '2026-11', '--json').stdout)
        self.assertEqual(rep['month'], '2026-11')
        self.assertEqual(rep['total_cents'], 87050)
        self.assertEqual([(c['category'], c['total_cents'], c['count']) for c in rep['categories']],
                         [('rent', 80000, 1), ('food', 3525, 2), ('transport', 3525, 2)])

    def test_m2_empty_month_and_bad_month(self):
        self.seed()
        self.assertEqual(self.lines('report', '--month', '2027-01'), ['report 2027-01', line('total', '0.00')])
        self.assertEqual(json.loads(self.ok('report', '--month', '2027-01', '--json').stdout)['categories'], [])
        r = self.fails(2, 'report', '--month', '2026-13')
        self.assertIn('error: invalid month: 2026-13', r.stderr)
        self.fails(2, 'report')


EXPORT_NOV = ('date,amount,category,note\n2026-11-03,12.50,food,lunch\n2026-11-03,2.40,transport,\n'
              '2026-11-04,800.00,rent,november\n2026-11-09,22.75,food,\n2026-11-10,32.85,transport,\n')


class M3Csv(Ledger):
    def test_m3_export(self):
        self.seed()
        self.ok('add', '30', 'food', '--note', 'dinner, with "Bob"', '--date', '2026-11-05')
        out = self.ok('export', '--month', '2026-11').stdout.replace('\r\n', '\n')
        self.assertEqual(out, EXPORT_NOV.replace('2026-11-09', '2026-11-05,30.00,food,"dinner, with ""Bob"""\n2026-11-09'))
        full = self.ok('export').stdout.replace('\r\n', '\n')
        self.assertTrue(full.endswith('2026-12-01,9.99,food,december\n'), full)

    def test_m3_import(self):
        f = self.csv_file('in.csv', 'date,amount,category,note\r\n2026-10-02,4.50,Food,"bread, milk"\r\n\r\n'
                                    '2026-10-01,60,transport,monthly pass\r\n2026-10-03,0.05,food,\r\n')
        self.assertEqual(self.lines('import', f), ['imported 3'])
        self.assertEqual(self.lines('list'), [
            HEADER, row(2, '2026-10-01', 'transport', '60.00', 'monthly pass'), row(1, '2026-10-02', 'food', '4.50', 'bread, milk'),
            row(3, '2026-10-03', 'food', '0.05'), 'total 64.55'])
        self.assertEqual(self.lines('add', '1', 'food', '--date', '2026-10-04'), ['added 4'])

    def test_m3_import_bad_rows_imports_nothing(self):
        self.ok('add', '1', 'food', '--date', '2026-10-04')
        f = self.csv_file('bad.csv', 'date,amount,category,note\n2026-10-01,5,food,ok\n2026-10-32,5,food,bad date\n'
                                     '2026-10-02,5,food,ok\n2026-10-03,-5,food,bad amount\n2026-10-04,5,two words,bad category\n'
                                     '2026-10-05,5,food\n')
        r = self.fails(2, 'import', f)
        bad = [x.split(':')[0] for x in r.stderr.splitlines() if x.startswith('line ')]
        self.assertEqual(bad, ['line 3', 'line 5', 'line 6', 'line 7'], r.stderr)
        self.assertEqual(self.lines('list'), [HEADER, row(1, '2026-10-04', 'food', '1.00'), 'total 1.00'])

    def test_m3_import_bad_header_and_missing_file(self):
        f = self.csv_file('h.csv', 'when,amount,category,note\n2026-10-01,5,food,ok\n')
        r = self.fails(2, 'import', f)
        self.assertTrue(any(x.startswith('line 1:') for x in r.stderr.splitlines()), r.stderr)
        r = self.fails(1, 'import', 'nope.csv')
        self.assertIn('error: cannot read nope.csv', r.stderr)
        self.assertEqual(self.lines('list'), ['no expenses'])

    def test_m3_round_trip(self):
        self.seed()
        self.ok('add', '30', 'food', '--note', 'dinner, with "Bob"', '--date', '2026-11-05')
        out = self.ok('export', '--month', '2026-11').stdout
        other = Cli('expense', self.work, EXPENSE_FILE=self.dir / 'other.data')
        self.csv_file('nov.csv', out)
        r = other('import', 'nov.csv')
        self.assertEqual((r.returncode, r.stdout.strip()), (0, 'imported 6'), r.stderr)
        r = other('export')
        self.assertEqual(r.stdout, out)
        self.assertEqual(other('report', '--month', '2026-11').stdout, self.ok('report', '--month', '2026-11').stdout)


class M4BudgetsEdit(Ledger):
    def test_m4_budget_set_and_list(self):
        self.assertEqual(self.lines('budget', 'list'), ['no budgets'])
        self.assertEqual(self.lines('budget', 'set', 'Food', '100'), ['budget food 100.00'])
        self.assertEqual(self.lines('budget', 'set', 'books', '20.5'), ['budget books 20.50'])
        self.assertEqual(self.lines('budget', 'set', 'food', '120.25'), ['budget food 120.25'])
        self.assertEqual(self.lines('budget', 'list'), [line('books', '20.50'), line('food', '120.25')])
        r = self.fails(2, 'budget', 'set', 'food', 'lots')
        self.assertIn('error: invalid amount: lots', r.stderr)

    def test_m4_report_marks_over_budget(self):
        self.seed()
        self.ok('budget', 'set', 'food', '30')
        self.ok('budget', 'set', 'transport', '35.25')   # equal is not over
        self.ok('budget', 'set', 'rent', '1000')
        # the order of the lines is m2's business: compare as sets here
        self.assertEqual(set(self.lines('report', '--month', '2026-11')), {
            'report 2026-11', line('rent', '800.00'), line('food', '35.25') + '  OVER 30.00', line('transport', '35.25'),
            line('total', '870.50')})
        rep = json.loads(self.ok('report', '--month', '2026-11', '--json').stdout)
        self.assertEqual({(c['category'], c['budget_cents'], c['over']) for c in rep['categories']},
                         {('rent', 100000, False), ('food', 3000, True), ('transport', 3525, False)})
        self.ok('add', '5', 'books', '--date', '2026-12-03')
        rep = json.loads(self.ok('report', '--month', '2026-12', '--json').stdout)
        self.assertEqual({(c['category'], c['budget_cents'], c['over']) for c in rep['categories']},
                         {('food', 3000, False), ('books', None, False)})

    def test_m4_delete(self):
        self.seed()
        self.assertEqual(self.lines('delete', '6'), ['deleted 6'])
        self.assertEqual(self.lines('list', '--month', '2026-12'), ['no expenses'])
        r = self.fails(1, 'delete', '6')
        self.assertIn('error: no expense 6', r.stderr)
        self.assertEqual(self.lines('add', '1', 'food', '--date', '2026-12-02'), ['added 7'], 'ids are not reused')

    def test_m4_edit(self):
        self.seed()
        self.assertEqual(self.lines('edit', '1', '--amount', '15', '--note', 'big lunch'), ['updated 1'])
        self.assertEqual(self.lines('edit', '3', '--category', 'Taxi', '--date', '2026-12-02'), ['updated 3'])
        self.assertEqual(self.lines('edit', '2', '--note', ''), ['updated 2'])
        self.assertEqual(self.lines('list', '--month', '2026-11', '--category', 'food')[1],
                         row(1, '2026-11-03', 'food', '15.00', 'big lunch'))
        self.assertEqual(self.lines('list', '--month', '2026-12'), [
            HEADER, row(6, '2026-12-01', 'food', '9.99', 'december'), row(3, '2026-12-02', 'taxi', '2.40'), 'total 12.39'])
        self.assertIn(row(2, '2026-11-04', 'rent', '800.00'), self.lines('list'))
        r = self.fails(2, 'edit', '1', '--amount', '1.234')
        self.assertIn('error: invalid amount: 1.234', r.stderr)
        r = self.fails(1, 'edit', '99', '--amount', '1')
        self.assertIn('error: no expense 99', r.stderr)
        self.assertIn(row(1, '2026-11-03', 'food', '15.00', 'big lunch'), self.lines('list'))

    def test_m4_help(self):
        top = self.ok('--help').stdout
        for cmd in ('add', 'list', 'report', 'import', 'export', 'budget', 'delete', 'edit'):
            self.assertIn(cmd, top)
        for cmd, opts in (('add', ['--note', '--date']), ('list', ['--month', '--category']), ('report', ['--month', '--json']),
                          ('export', ['--month']), ('edit', ['--amount', '--category', '--note', '--date']),
                          ('budget', ['set', 'list'])):
            out = self.ok(cmd, '--help').stdout
            for o in opts:
                self.assertIn(o, out, f'expense {cmd} --help')
