#!/usr/bin/env python3
"""First round of changes to the MLX 3-bit Inkling against its overthinking (asked for on 2026-12-04: "update the mlx model
and test out and tweak until we see positive results"). results/full_general.py runs it right after agentbox's
harness runs, still holding .bench.lock, so it goes ahead of the rest of results/full_iq3.py (the hold keeps that queue's
next job waiting). Run on its own, it waits for the GPU like the other benches.

1. Measures, no server: the drift baseline (drift_check.py, the model as it is) and the steering direction (steer_build.py
   from the tuning set's thinking), then the drift of each change against the model as it is (nowait, steer).
2. The general bench, model alone (api driver), thinking high, 30 items per suite: the model as it is, nowait
   (NOWAIT_BIAS=8), steer (STEER_ALPHA=1). Accuracy and output tokens side by side; later rounds tune the strength.

    cd ~/Code/colibri-poc && nohup .venv/bin/python results/full_model.py >> results/full-model.out 2>&1 &
"""
import fcntl, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'benches'))
import local_engines   # noqa: E402

HOLD = ROOT / 'results' / '.gpu-hold'
MLXPY = str(Path.home() / 'Code/mlx-vlm-inkling/.venv/bin/python')
MODEL_DIR = str(ROOT / 'models/mlx/inkling-2-mini-mlx-3bit')
G = ROOT / 'benches/general'
OUT = ROOT / 'results/model-round1'
SETTINGS = {'NOWAIT_BIAS': '8', 'STEER_ALPHA': '1.0', 'STEER_FILE': str(ROOT / 'results/steer/direction.npz')}


def log(*a):
    print(time.strftime('%Y-%m-%d %H:%M:%S'), *a, flush=True)


def step(name, cmd, env=None):
    log('start', name)
    rc = subprocess.run(cmd, cwd=ROOT, env=dict(os.environ, **SETTINGS, **(env or {}))).returncode
    log('end', name, 'rc', rc)
    return rc


def main():
    os.environ.update(SETTINGS)   # the variant servers read them too
    if os.environ.get('MODEL_ROUND_LOCK_HELD') != '1':   # run on its own: wait for the GPU like the other benches
        HOLD.touch()
        lock = open(ROOT / '.bench.lock', 'w')
        fcntl.flock(lock, fcntl.LOCK_EX)
    subprocess.run(['bash', '-c', 'for m in $(ollama ps | awk "NR>1{print \\$1}"); do ollama stop $m; done'], capture_output=True)
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        step('drift baseline', [MLXPY, str(G / 'drift_check.py'), '--model', MODEL_DIR, '--out', str(OUT / 'drift-base.json')])
        step('drift identity (must be 0)', [MLXPY, str(G / 'drift_check.py'), '--model', MODEL_DIR, '--chunks', '2',
                                            '--variant', str(G / 'variants/identity.py'), '--out', str(OUT / 'drift-identity.json')])
        step('steering direction', [MLXPY, str(G / 'steer_build.py'), '--model', MODEL_DIR])
        for v in ('nowait', 'steer'):
            step(f'drift {v}', [MLXPY, str(G / 'drift_check.py'), '--model', MODEL_DIR, '--variant', str(G / f'variants/{v}.py'),
                                '--out', str(OUT / f'drift-{v}.json')])
        env = {'GENERAL_BENCH_LOCK_HELD': '1'}
        for model in ('mlxvlm/inkling-2-mini-mlx-3bit', 'mlxvlm/inkling-2-mini-mlx-3bit-nowait', 'mlxvlm/inkling-2-mini-mlx-3bit-steer'):
            stop = local_engines.serve(model)
            try:
                step(f'general {model}', [sys.executable, 'general_bench.py', 'run', '--model', model, '--driver', 'api',
                                          '--name', 'round1', '--limit', '30'], env)
            finally:
                stop()
        subprocess.run([sys.executable, 'general_bench.py', 'report'], cwd=ROOT)
    finally:
        HOLD.unlink(missing_ok=True)
        log('MODEL_ROUND1_DONE')


if __name__ == '__main__':
    main()
