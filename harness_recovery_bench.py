"""Run real Agentbox controller regressions without a model or GPU.

TAP and revision metadata remain separate from live coding scores.
"""
import argparse
import datetime
import json
import hashlib
import os
from pathlib import Path
import re
import signal
import subprocess
import time

ROOT = Path(__file__).resolve().parent
FILES = (
    'planning-extension.test.mjs',
    'planning-progress-loop.test.mjs',
    'worker-recovery.test.mjs',
    'worker-recovery-pi.test.mjs',
    'planning-source-repair-pi.test.mjs',
)


def summarize(tap, returncode, timed_out=False):
    counts = {}
    for key in ('tests', 'pass', 'fail', 'cancelled', 'skipped', 'todo'):
        values = re.findall(r'^# ' + key + r' (\d+)\s*$', tap, re.M)
        counts[key] = int(values[-1]) if values else None
    complete = all(value is not None for value in counts.values())
    passed = (complete and counts['tests'] > 0 and
              counts['pass'] == counts['tests'] and
              all(counts[key] == 0 for key in ('fail', 'cancelled', 'skipped', 'todo')) and
              returncode == 0 and not timed_out)
    return dict(counts=counts, passed=passed, timed_out=timed_out, returncode=returncode)


def run(repo, out, timeout):
    repo, out = repo.resolve(), out.resolve()
    missing = [name for name in FILES if not (repo / 'test' / name).is_file()]
    if missing:
        raise ValueError('Missing Agentbox tests: ' + ', '.join(missing))
    if not (timeout > 0):
        raise ValueError('timeout must be positive')
    # These switches turn scripted tests into GPU/live-model experiments.
    env = {k: v for k, v in os.environ.items() if not k.startswith('AGENTBOX_LIVE_')}
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
    status = subprocess.check_output(['git', 'status', '--porcelain'], cwd=repo, text=True)
    dirty = bool(status.strip())
    tracked_diff = subprocess.check_output(['git', 'diff', 'HEAD', '--binary'], cwd=repo)
    hashes = {name: hashlib.sha256((repo / 'test' / name).read_bytes()).hexdigest() for name in FILES}
    command = ['node', '--test', '--test-reporter=tap', '--test-concurrency=1',
               *['test/' + name for name in FILES]]
    out.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    timed_out = False
    with (out / 'controller.tap').open('w') as log:
        proc = subprocess.Popen(command, cwd=repo, env=env, stdout=log,
                                stderr=subprocess.STDOUT, start_new_session=True)
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
    result = summarize((out / 'controller.tap').read_text(), proc.returncode, timed_out)
    result.update(schema_version=1, mode='scripted-controller-real-pi',
                  model_quality_measured=False, agentbox_revision=revision,
                  agentbox_dirty=dirty, tracked_changes=bool(tracked_diff),
                  tracked_diff_sha256=hashlib.sha256(tracked_diff).hexdigest(),
                  test_sha256=hashes, command=command, elapsed_s=time.monotonic()-started,
                  recorded_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--agentbox-repo', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True, help='new private results directory')
    parser.add_argument('--timeout', type=float, default=600)
    args = parser.parse_args()
    result = run(args.agentbox_repo, args.out, args.timeout)
    print(json.dumps(result, indent=2))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
