"""lab_app/scorecard.py and the grid's queue hook (actions 'best' kind), added 2026-12-03."""
import sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'lab_app'))
sys.path.insert(0, str(ROOT))
import scorecard as S   # noqa: E402
import actions          # noqa: E402


class ScorecardTests(unittest.TestCase):
    def test_family_groups_quantizations_and_engines(self):
        self.assertEqual(S.family_of('inkling-2-mini:26b-a5b-iq3'), ('inkling-2-mini:26b-a5b', 'iq3'))
        self.assertEqual(S.family_of('inkling-2-mini:26b-a5b-nvfp4'), ('inkling-2-mini:26b-a5b', 'nvfp4'))
        self.assertEqual(S.family_of('qwen3.8:27b-mlx'), ('qwen3.8:27b', 'mlx'))
        self.assertEqual(S.family_of('mtplx/qwen3.8-27b-bare'), ('qwen3.8:27b', 'mtplx bare'))
        self.assertEqual(S.family_of('gemma4:e4b-mlx'), ('gemma4:e4b', 'mlx'))
        self.assertEqual(S.family_of('deepseek/flash'), ('deepseek/flash', ''))

    def test_canon_and_queue_job_bench(self):
        self.assertEqual(S.canon('ollama/gpt-oss:20b'), 'gpt-oss:20b')
        for desc, bench in (('agentic-v4 agentbox', 'agentic-v4'), ('mini en', 'mini-en'), ('mini lang', 'mini-lang'),
                            ('family standard', 'family'), ('family hard', 'family-hard'), ('vision-v1 think on', 'vision-v1'),
                            ('music-code-v1', 'music-code-v1'), ('arena-v4-open agentbox', 'arena-v4-open')):
            self.assertEqual(S.bench_of_job(desc), bench, desc)

    def test_live_cells_from_both_queues(self):
        q = dict(running=True, jobs=[dict(desc='agentic-v6 agentbox', model='m:1b-x', state='running'),
                                     dict(desc='mini en', model='m:1b-x', state='pending'),
                                     dict(desc='mini lang', model='m:1b-x', state='done')])
        lab = dict(items=[dict(kind='best', args=dict(bench='vision-v2', model='m:1b-x'))])
        live = S.live_cells(q, lab)
        self.assertEqual(live[('m:1b-x', 'agentic-v6')], 'running')
        self.assertEqual(live[('m:1b-x', 'mini-en')], 'queued')
        self.assertEqual(live[('m:1b-x', 'vision-v2')], 'queued')
        self.assertNotIn(('m:1b-x', 'mini-lang'), live)
        self.assertEqual(S.live_cells(dict(running=False, jobs=q['jobs']), None), {})   # a stopped queue runs nothing

    def test_scorecard_reads_the_results(self):
        sc = S.scorecard()
        self.assertTrue(sc['benches'] and sc['models'])
        self.assertEqual(sc['errors'], [])
        for c in sc['cells']:
            if c.get('n'):
                self.assertLessEqual(c['score'], c['total'])
                self.assertTrue(c['low'] <= c['pct'] <= c['high'])

    def test_run_detail_rejects_paths(self):
        with self.assertRaises(ValueError):
            S.run_detail('../etc')


class BestJobTests(unittest.TestCase):
    def setUp(self):
        self.models = actions.ollama_models
        actions.ollama_models = lambda: ['m:1b-x']

    def tearDown(self):
        actions.ollama_models = self.models

    def test_commands(self):
        argv, _ = actions.build_command('best', dict(bench='agentic-v6', model='m:1b-x'))
        self.assertIn('--mode', argv); self.assertEqual(argv[argv.index('--bench') + 1], 'agentic-v6')
        argv, _ = actions.build_command('best', dict(bench='media-v1', model='m:1b-x'))
        self.assertEqual(argv[0], 'env'); self.assertTrue(argv[1].startswith('BENCHES_DIR='))
        argv, _ = actions.build_command('best', dict(bench='family-hard', model='m:1b-x'))
        self.assertEqual(argv[argv.index('--suite') + 1], 'hard')
        argv, _ = actions.build_command('best', dict(bench='mini-lang', model='m:1b-x'))
        self.assertEqual(argv[argv.index('--cases') + 1], 'lang')

    def test_refuses_unknown(self):
        with self.assertRaises(actions.ActionError):
            actions.build_command('best', dict(bench='arena-v4', model='m:1b-x'))
        with self.assertRaises(actions.ActionError):
            actions.build_command('best', dict(bench='agentic-v4', model='not-installed'))


if __name__ == '__main__':
    unittest.main()
