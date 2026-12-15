import importlib.util
from pathlib import Path
import unittest
import json
import subprocess
import tempfile
from unittest.mock import patch, MagicMock

from harness_recovery_bench import FILES, run

from harness_recovery_bench import summarize

ROOT = Path(__file__).resolve().parents[1]


def tap(**overrides):
    counts = dict(tests=13, pass_=13, fail=0, cancelled=0, skipped=0, todo=0)
    counts.update(overrides)
    return '\n'.join(f'# {k.rstrip("_")} {v}' for k, v in counts.items())


class RecoveryBench(unittest.TestCase):
    def test_scripted_success_requires_complete_execution(self):
        self.assertTrue(summarize(tap(), 0)['passed'])
        for text, code, timeout in [
            (tap(pass_=12, skipped=1), 0, False),
            (tap(pass_=12, fail=1), 1, False),
            ('', 0, False), (tap(), 1, False), (tap(), 0, True),
            (tap(tests=0, pass_=0), 0, False),
            (tap(pass_=12, cancelled=1), 0, False),
        ]:
            with self.subTest(text=text, code=code, timeout=timeout):
                self.assertFalse(summarize(text, code, timeout)['passed'])

    def test_fixtures_reject_original_and_accept_reference(self):
        path = ROOT / 'benches/recovery-v1/tasks.py'
        spec = importlib.util.spec_from_file_location('recovery_tasks', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.validate(), 0)


class RunnerSafety(unittest.TestCase):
    def test_timeout_kills_process_group_and_records_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / 'repo'
            (repo / 'test').mkdir(parents=True)
            for name in FILES:
                (repo / 'test' / name).write_text('// fixture')
            proc = MagicMock(pid=123, returncode=-15)
            proc.wait.side_effect = [subprocess.TimeoutExpired('node', 1), 0]
            with patch('harness_recovery_bench.subprocess.check_output', side_effect=['abc\n', '', b'']), \
                 patch('harness_recovery_bench.subprocess.Popen', return_value=proc) as popen, \
                 patch('harness_recovery_bench.os.killpg') as kill, \
                 patch.dict('os.environ', {'AGENTBOX_LIVE_REPAIR_MODEL': 'do-not-run'}):
                out = Path(tmp) / 'out'
                result = run(repo, out, 1)
                self.assertFalse(result['passed'])
                self.assertTrue(json.loads((out / 'result.json').read_text())['timed_out'])
                kill.assert_called_once()
                self.assertTrue(popen.call_args.kwargs['start_new_session'])
                self.assertNotIn('AGENTBOX_LIVE_REPAIR_MODEL', popen.call_args.kwargs['env'])

    @unittest.skipUnless(Path('/usr/bin/sandbox-exec').exists(), 'macOS sandbox')
    def test_sandbox_blocks_reference_but_allows_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp).resolve()
            public = work / 'visible.txt'
            public.write_text('workspace content')
            command = ['/usr/bin/sandbox-exec', '-f', str(ROOT / 'benches/recovery-v1/sandbox.sb'),
                       '-D', f'WORKSPACE={work}', '-D', f'SESSIONS={work}',
                       '-D', f'HOME={Path.home()}', '-D', f'REPO={ROOT}', '/bin/cat']
            ok = subprocess.run(command + [str(public)], capture_output=True)
            denied = subprocess.run(command + [str(ROOT / 'benches/recovery-v1/tasks.py')], capture_output=True)
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertEqual(ok.stdout, b'workspace content')
            self.assertNotEqual(denied.returncode, 0)
            self.assertEqual(denied.stdout, b'')
