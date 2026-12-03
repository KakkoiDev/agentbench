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

    def steps(self, bench):
        import json
        argv, _ = actions.build_command('best', dict(bench=bench, model='m:1b-x'))
        self.assertTrue(argv[1].endswith('bench_run.py'))   # mini is paused around every grid run
        return json.loads(argv[2])

    def test_commands(self):
        s = self.steps('agentic-v6')[0]
        self.assertIn('--mode', s); self.assertEqual(s[s.index('--bench') + 1], 'agentic-v6')
        s = self.steps('media-v1')[0]
        self.assertEqual(s[0], 'env'); self.assertTrue(s[1].startswith('BENCHES_DIR='))
        s = self.steps('family-hard')[0]
        self.assertEqual(s[s.index('--suite') + 1], 'hard')
        s = self.steps('mini-lang')[0]
        self.assertEqual(s[s.index('--cases') + 1], 'lang')
        arena = self.steps('arena-v4')
        self.assertEqual(len(arena), 2); self.assertIn('challenge-run', arena[1])
        self.assertEqual(arena[1][arena[1].index('challenge-run') + 1], 'results/arena-v4-m-1b-x-best-agentbox-r1')

    def test_refuses_unknown(self):
        with self.assertRaises(actions.ActionError):
            actions.build_command('best', dict(bench='quality', model='m:1b-x'))
        with self.assertRaises(actions.ActionError):
            actions.build_command('best', dict(bench='agentic-v4', model='not-installed'))


class BenchRunTests(unittest.TestCase):
    def test_steps_in_order_stop_at_failure_and_resume_mini(self):
        import bench_run, sys as _s
        calls = []
        saved = bench_run.pause, _s.argv
        bench_run.pause = lambda on: calls.append(on)
        try:
            _s.argv = ['bench_run.py', '[["true"], ["false"], ["sh", "-c", "exit 7"]]']
            self.assertEqual(bench_run.main(), 1)          # stopped at the failing step; the third never ran
            self.assertEqual(calls, [True, False])        # paused, then resumed
        finally:
            bench_run.pause, _s.argv = saved


if __name__ == '__main__':
    unittest.main()
