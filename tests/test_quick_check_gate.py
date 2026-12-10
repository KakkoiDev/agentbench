"""2026-12-11 (owner: "make sure our way of checking models: does it work, then quick tests (including, does it handle
parallel requests)"). Majorana-1 on the llama.cpp-mach fork read prompts at 0.5 tok/s: the old check went straight into
32k-token prompts and would have spent hours before failing. Stage 1 now answers "does it work" in a few minutes."""
import sys, threading, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'benches'))
import quick_check as Q   # noqa: E402


class FakeSrv:
    """A server that answers like a model: right, wrong, slow, failing, or failing only when two requests overlap."""
    def __init__(self, answer=lambda q: '391' if '17' in q else 'OK', delay=0.0, fail=None, overlap_fails=False, cap=1):
        self.answer, self.delay, self.fail, self.overlap_fails = answer, delay, fail, overlap_fails
        self.model, self.kind, self.busy, self.lock, self.cap = 'fake/model', 'engine', 0, threading.Lock(), cap

    def stream(self, messages, max_tokens, effort=None, tools=None, timeout=300):
        q = messages[-1]['content']
        with self.lock:
            self.busy += 1
            overlap = self.busy > 1
        try:
            if self.fail:
                raise OSError(self.fail)
            if self.overlap_fails and overlap:
                raise OSError('connection reset')
            time.sleep(self.delay)
            if self.delay > timeout:
                raise TimeoutError('timed out')
            for p, a in Q.PARALLEL_ITEMS:
                if p in q:
                    return dict(content=f'Answer: {a}', reasoning='', total=self.delay, completion_tokens=20, ttft=0.1)
            return dict(content=self.answer(q), reasoning='', total=self.delay, completion_tokens=5, ttft=0.1)
        finally:
            with self.lock:
                self.busy -= 1


class Works(unittest.TestCase):
    def test_a_working_model_passes(self):
        w = Q.works(FakeSrv())
        self.assertTrue(w['ok'], w)
        self.assertEqual([x['ok'] for x in w['items']], [True, True])
        self.assertTrue(w['together']['ok'])

    def test_long_working_is_graded_on_the_whole_answer_with_room_to_finish(self):
        # 2026-12-11, LFM2.5 on Ollama: 200 tokens cut its working ("Pens: 23 x 17 =") and the grade read only the first
        # 80 characters kept for the record
        seen = []
        srv = FakeSrv()
        inner = srv.stream
        def stream(messages, max_tokens, **kw):
            seen.append(max_tokens)
            r = inner(messages, max_tokens, **kw)
            r['content'] = 'Working it out step by step. ' * 10 + r['content']
            return r
        srv.stream = stream
        srv.kind = 'ollama'
        w = Q.works(srv)
        self.assertTrue(w['ok'], w)
        self.assertGreaterEqual(min(seen), 2000)

    def test_a_wrong_answer_fails_with_the_reason(self):
        w = Q.works(FakeSrv(answer=lambda q: '390' if '17' in q else 'OK'))
        self.assertFalse(w['ok'])
        self.assertIn('wrong answer', w['why'])

    def test_an_empty_answer_fails(self):
        w = Q.works(FakeSrv(answer=lambda q: ''))
        self.assertFalse(w['ok'])
        self.assertIn('no answer', w['why'])

    def test_a_server_error_fails(self):
        w = Q.works(FakeSrv(fail='HTTP 500'))
        self.assertFalse(w['ok'])
        self.assertIn('HTTP 500', w['why'])

    def test_too_slow_fails_within_the_limit(self):
        old = Q.WORKS_LIMIT_S
        Q.WORKS_LIMIT_S = 0.05
        try:
            t = time.time()
            w = Q.works(FakeSrv(delay=0.2))
            self.assertFalse(w['ok'])
            self.assertIn('too slow', w['why'])
            self.assertLess(time.time() - t, 2, 'stops at the first slow answer')
        finally:
            Q.WORKS_LIMIT_S = old

    def test_two_requests_at_once_need_complete_answers_not_right_ones(self):
        # 2026-12-11: LFM2.5 got one word problem wrong at its own sampling (6/7 right in the parallel test): stage 1 asks
        # whether the server works, the quick tests measure how smart the model is
        srv = FakeSrv()
        inner = srv.stream
        def stream(messages, max_tokens, **kw):
            r = inner(messages, max_tokens, **kw)
            if r['content'] == 'Answer: 227':
                r['content'] = 'Answer: 226'
            return r
        srv.stream = stream
        w = Q.works(srv)
        self.assertTrue(w['ok'], w)
        self.assertEqual(w['together']['right'], 1)

    def test_two_requests_at_once_must_both_end_in_an_answer(self):
        srv = FakeSrv()
        inner = srv.stream
        def stream(messages, max_tokens, **kw):
            r = inner(messages, max_tokens, **kw)
            if r['content'] == 'Answer: 227':
                r['content'] = 'The second train'
            return r
        srv.stream = stream
        w = Q.works(srv)
        self.assertFalse(w['ok'])
        self.assertIn('incomplete', w['why'])

    def test_two_requests_at_once_must_both_answer(self):
        w = Q.works(FakeSrv(overlap_fails=True, delay=0.05))
        self.assertFalse(w['ok'])
        self.assertIn('two requests at once', w['why'])


class Parallel(unittest.TestCase):
    def test_levels_above_the_server_s_slots_run_queued_not_skipped(self):
        old = (Q.max_parallel, Q.bench_env.memory)
        Q.max_parallel = lambda srv: 1
        Q.bench_env.memory = lambda: {'free_gb': 20}
        try:
            out = Q.parallel(FakeSrv(delay=0.01))
        finally:
            Q.max_parallel, Q.bench_env.memory = old
        self.assertEqual([x['n'] for x in out], [1, 2, 4])
        self.assertTrue(all('skipped' not in x for x in out), out)
        self.assertEqual([x.get('queued', False) for x in out], [False, True, True])
        self.assertEqual([x['right'] for x in out], [1, 2, 4])


class Check(unittest.TestCase):
    def test_a_model_that_does_not_work_stops_before_the_slow_tests(self):
        calls = []
        old = {k: getattr(Q, k) for k in ('Server', 'window_and_speed', 'smarts', 'parallel', 'agent_task', 'memory_gb', 'OUT')}
        srv = FakeSrv(answer=lambda q: '')
        srv.start = srv.stop = lambda: None
        srv.pid = lambda: None
        Q.Server = lambda m: srv
        for k in ('window_and_speed', 'smarts', 'parallel', 'agent_task'):
            setattr(Q, k, lambda *a, k=k: calls.append(k) or {})
        Q.OUT = Path(__import__('tempfile').mkdtemp())
        try:
            r = Q.check('fake/model')
        finally:
            for k, v in old.items():
                setattr(Q, k, v)
        self.assertEqual(calls, [])
        self.assertFalse(r['works']['ok'])
        self.assertIn('does not work', r['error'])


if __name__ == '__main__':
    unittest.main()


class Recall(unittest.TestCase):
    def test_recall_gives_every_model_room_to_answer(self):
        # 2026-12-11: LFM2.5 on Ollama answered '' three times at 60 tokens (0/3); the llama.cpp build with 4000: 3/3
        seen = []
        srv = FakeSrv(answer=lambda q: '')
        srv.kind = 'ollama'
        srv.stream = lambda messages, max_tokens, **kw: seen.append(max_tokens) or dict(content='x', reasoning='', total=1, ttft=1, completion_tokens=1, prompt_tokens=10, decode_s=1)
        Q.window_and_speed(srv)
        self.assertGreaterEqual(min(seen[:3]), 2000)
