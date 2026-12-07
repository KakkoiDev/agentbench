#!/usr/bin/env python3
"""agentbox's harness tuned on the general bench (asked for on 2026-12-04: "let's use those tests to improve the harness
agentbox to the max first"). Runs right after the 3-bit's agentic-v6 job, ahead of the rest of results/full_iq3.py: the
hold (results/.gpu-hold) keeps that queue's next job from starting, and this holds .bench.lock for all its runs.

The 4-bit Inkling (mini's model), 30 items per suite spread through it, pi driver, one variant each:
  baseline   agentbox's harness, thinking high (what agentbox gives today)
  rules-off  the same without Inkling's two prompt rules (thinking budget, ship then improve)
  medium     agentbox's harness, thinking medium
  bare       no harness parts

    cd ~/Code/colibri-poc && nohup .venv/bin/python results/full_general.py >> results/full-general.out 2>&1 &
"""
import fcntl, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOLD = ROOT / 'results' / '.gpu-hold'
MODEL = 'ollama/inkling-2-mini:26b-a5b-nvfp4'
LIMIT = '30'
VARIANTS = [
    ('baseline', []),
    ('rules-off', ['--env', 'PI_KEEP_GOING_RULES=off']),
    ('medium', ['--thinking', 'medium']),
    ('bare', ['--harness', 'bare']),
]


def log(*a):
    print(time.strftime('%Y-%m-%d %H:%M:%S'), *a, flush=True)


def main():
    HOLD.touch()   # the main queue's next job waits (results/quiet_run.py)
    out = ROOT / 'results' / 'full-iq3.out'
    log('waiting for the 3-bit agentic-v6 job to end')
    # SKIP_V6_WAIT=1: start now (2026-12-04: the harness round goes first; the main queue waits on the hold and the lock)
    while os.environ.get('SKIP_V6_WAIT') != '1' and 'best end inkling-2-mini:26b-a5b-iq3 agentic-v6' not in out.read_text(errors='replace'):
        if subprocess.run(['pgrep', '-f', 'results/full_iq3.py'], capture_output=True).returncode != 0:
            break
        time.sleep(30)
    lock = open(ROOT / '.bench.lock', 'w')
    log('taking .bench.lock')
    fcntl.flock(lock, fcntl.LOCK_EX)
    subprocess.run(['ollama', 'stop', 'inkling-2-mini:26b-a5b-iq3'], capture_output=True)
    env = dict(os.environ, GENERAL_BENCH_LOCK_HELD='1')
    try:
        for name, extra in VARIANTS:
            log('general start', name)
            rc = subprocess.run([sys.executable, 'general_bench.py', 'run', '--model', MODEL, '--name', name, '--limit', LIMIT, *extra],
                                cwd=ROOT, env=env).returncode
            log('general end', name, 'rc', rc)
        subprocess.run([sys.executable, 'general_bench.py', 'report'], cwd=ROOT)
        log('GENERAL_DONE')
        # then the first round of model changes, with the lock still held (else the queue's waiting job takes it)
        subprocess.run([sys.executable, 'results/full_model.py'], cwd=ROOT,
                       env=dict(os.environ, MODEL_ROUND_LOCK_HELD='1'), stdout=open(ROOT / 'results/full-model.out', 'a'), stderr=subprocess.STDOUT)
    finally:
        HOLD.unlink(missing_ok=True)   # the main queue goes on
        log('GENERAL_AND_MODEL_DONE')


if __name__ == '__main__':
    main()
