"""The general bench grades right, with no model: HumanEval+'s reference solutions pass in the sandbox and wrong code fails;
answers are read from typical replies; each IFEval check accepts a right reply and refuses a wrong one.

    .venv/bin/python -m pytest benches/general/test_general.py   (or: .venv/bin/python benches/general/test_general.py)
"""
import json, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
import general_bench as G  # noqa: E402
import ifeval_checks as I  # noqa: E402


def canonical():
    """HumanEval+'s reference solutions, from the downloaded dataset when it is there (raw/ is not in git)."""
    try:
        import pyarrow.parquet as pq
    except ImportError:
        return {}
    files = list((HERE / 'raw/humanevalplus/data').glob('test-*.parquet'))
    return {r['task_id']: r['prompt'] + r['canonical_solution'] for r in pq.read_table(files[0]).to_pylist()} if files else {}


class Grading(unittest.TestCase):
    def test_numbers_and_letters(self):
        item = {'answer': '1200'}
        self.assertTrue(G.grade('gsm8k', item, 'So 12 * 100 = 1,200.\nAnswer: 1,200', None)[0])
        self.assertTrue(G.grade('gsm8k', item, 'The total is $1200.', None)[0])
        self.assertFalse(G.grade('gsm8k', item, 'Answer: 120', None)[0])
        m = {'answer': 'C', 'options': list('abcd')}
        self.assertTrue(G.grade('mmlu', m, 'B looks right at first, but...\nAnswer: C', None)[0])
        self.assertTrue(G.grade('mmlu', m, 'Answer: (C)', None)[0])
        self.assertFalse(G.grade('mmlu', m, 'Answer: B', None)[0])

    def test_humaneval_sandbox(self):
        items = {i['id']: i for i in G.load('humaneval')}
        ref = canonical()
        if not ref:
            self.skipTest('no pyarrow or no raw dataset here')
        with tempfile.TemporaryDirectory() as d:
            for tid in list(items)[:6]:
                ok, detail = G.run_humaneval(items[tid], '```python\n' + ref[tid] + '\n```', Path(d))
                self.assertTrue(ok, f'{tid}: the reference solution failed: {detail}')
                bad = f'def {items[tid]["entry_point"]}(*a, **k):\n    return None\n'
                self.assertFalse(G.run_humaneval(items[tid], '```python\n' + bad + '```', Path(d))[0], f'{tid}: wrong code passed')
            net = 'import urllib.request\nurllib.request.urlopen("http://example.com", timeout=5)\n' + ref[list(items)[0]]
            self.assertFalse(G.run_humaneval(items[list(items)[0]], '```python\n' + net + '\n```', Path(d))[0], 'the sandbox let code reach the network')

    def test_ifeval_checks(self):
        ok = I.CHECKS
        self.assertTrue(ok['punctuation:no_comma']('no commas here', {}))
        self.assertFalse(ok['punctuation:no_comma']('one, two', {}))
        self.assertTrue(ok['length_constraints:number_words']('a b c', {'relation': 'less than', 'num_words': 4}))
        self.assertFalse(ok['length_constraints:number_words']('a b c d e', {'relation': 'less than', 'num_words': 4}))
        self.assertTrue(ok['change_case:english_lowercase']('all lower', {}))
        self.assertFalse(ok['change_case:english_lowercase']('Not all', {}))
        self.assertTrue(ok['detectable_format:title']('<<My Title>>\ntext', {}))
        self.assertFalse(ok['detectable_format:title']('My Title', {}))
        self.assertTrue(ok['detectable_format:json_format']('```json\n{"a": 1}\n```', {}))
        self.assertFalse(ok['detectable_format:json_format']('{a: 1', {}))
        self.assertTrue(ok['detectable_format:number_bullet_lists']('* one\n* two', {'num_bullets': 2}))
        self.assertFalse(ok['detectable_format:number_bullet_lists']('* one', {'num_bullets': 2}))
        self.assertTrue(ok['startend:end_checker']('Done. Any other questions?', {'end_phrase': 'Any other questions?'}))
        self.assertTrue(ok['combination:two_responses']('first\n******\nsecond', {}))
        self.assertFalse(ok['combination:two_responses']('same\n******\nsame', {}))
        self.assertTrue(ok['detectable_content:postscript']('body\nP.S. later', {'postscript_marker': 'P.S.'}))
        self.assertTrue(ok['keywords:frequency']('cat cat dog', {'keyword': 'cat', 'relation': 'at least', 'frequency': 2}))
        self.assertTrue(ok['startend:quotation']('"quoted"', {}))
        self.assertTrue(ok['detectable_format:constrained_response']('My answer is yes.', {}))
        # every sampled prompt's instructions have a check
        for item in G.load('ifeval'):
            self.assertTrue(all(i in ok for i in item['instruction_id_list']), item['id'])

    def test_samples(self):
        self.assertEqual([len(G.load(s)) for s in G.SUITES], [150, 80, 210, 150])
        self.assertEqual(len({i['category'] for i in G.load('mmlu')}), 14)


if __name__ == '__main__':
    unittest.main(verbosity=2)
