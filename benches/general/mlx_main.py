#!/usr/bin/env python3
"""MLX built from main for the M6's neural accelerators, on the MLX 3-bit Inkling (2026-12-07, owner: "Can't we do it now?";
docs/inkling-3bit-mlx.md step 5). MLX #4802 (merged 2026-11-27, not released) multiplies 8-bit-quantized weights with
int8 tensor ops (1.34-1.52x on the M6 for those matmuls); our model's attention, embeddings and head are 8-bit, its
experts 3-bit (not covered). Expect a prompt-reading gain only.

1. Build: a clone of mlx-vlm's venv (.venv-mlxmain, APFS copy) gets MLX from ~/Code/mlx-main/src (main), built with
   Xcode's Metal toolchain. The serving venv is not touched.
2. Compare the plain build (released MLX 0.32.5) with -mlxmain: prompt reading at 4k/16k/48k tokens (fresh prompts),
   writing speed, the same answers at temperature 0 on short questions, one real agent task each.

    queue: results/bench_queue.py add script benches/general/mlx_main.py     -> results/mlx-main.json
"""
import json, os, shutil, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kv_check as K   # noqa: E402

LE, ROOT = K.LE, K.ROOT
VENV = Path.home() / 'Code/mlx-vlm-inkling/.venv'
NEW = Path.home() / 'Code/mlx-vlm-inkling/.venv-mlxmain'
SRC = Path.home() / 'Code/mlx-main/src'
XCODE = '/Applications/Xcode.app/Contents/Developer'
OUT = ROOT / 'results/mlx-main.json'
MODELS = [K.BASE, K.BASE + '-mlxmain']
QUESTIONS = ['What is 17 * 23? Answer with the number only.', 'Name the capital of Australia. One word.',
             'Write a Python one-liner that reverses a string s.']


def build():
    if not NEW.exists():
        subprocess.run(['cp', '-c', '-R', str(VENV), str(NEW)], check=True)
    env = dict(os.environ, DEVELOPER_DIR=XCODE, CMAKE_BUILD_PARALLEL_LEVEL='8', MACOSX_DEPLOYMENT_TARGET='15.0')
    if subprocess.run(['xcrun', 'metal', '--version'], env=env, capture_output=True).returncode != 0:
        sys.exit('Metal toolchain missing: xcodebuild -downloadComponent MetalToolchain (with DEVELOPER_DIR=Xcode)')
    t = time.time()
    r = subprocess.run(['uv', 'pip', 'install', '--python', str(NEW / 'bin/python'), '--reinstall-package', 'mlx', str(SRC)],
                       env=env, capture_output=True, text=True)
    if r.returncode:
        sys.exit('MLX build failed:\n' + r.stdout[-3000:] + r.stderr[-3000:])
    v = subprocess.run([str(NEW / 'bin/python'), '-c', 'import mlx.core as mx; print(mx.__version__)'], capture_output=True, text=True).stdout.strip()
    head = subprocess.run(['git', '-C', str(SRC), 'log', '-1', '--format=%h %ci'], capture_output=True, text=True).stdout.strip()
    return dict(version=v, commit=head, build_min=round((time.time() - t) / 60, 1))


def measure(model):
    stop = LE.serve(model)
    log = LE.LOGS / f"{model.replace('/', '-')}.log"
    res = dict(model=model, prefill={}, answers=[])
    try:
        for size in (4_000, 16_000, 48_000):
            start = log.stat().st_size
            K.chat(model, f'[{model} {size} {time.time()}]\n' + K.corpus(int(size * 2.7)) + '\n\nHow many files are above? One number.', 20)
            p = K.prefill_s(log, start)
            toks, secs = sum(x['prompt'] - x['cached'] for x in p), sum(x['seconds'] for x in p)
            res['prefill'][size] = dict(tokens=toks, seconds=round(secs, 1), tok_s=round(toks / max(secs, 0.01)))
            print(model, 'prefill', size, res['prefill'][size], flush=True)
        start = log.stat().st_size
        answer, usage, wall = K.chat(model, 'Write a Python token-bucket rate limiter class with a decorator. Code only.', 600)
        pre = sum(x['seconds'] for x in K.prefill_s(log, start))
        res['decode_tok_s'] = round((usage.get('completion_tokens') or 0) / max(0.1, wall - pre), 1)
        res['answers'] = [K.chat(model, q, 200)[0].strip()[:300] for q in QUESTIONS]
    finally:
        stop()
    res['real_task'] = K.real_task(model)
    return res


def main():
    out = json.loads(OUT.read_text()) if OUT.exists() else {}
    out['build'] = build()
    print('built', out['build'], flush=True)
    for m in MODELS:
        try:
            out[m] = measure(m)
        except Exception as e:
            out[m] = dict(model=m, error=str(e)[:500])
        OUT.write_text(json.dumps(out, indent=1))
    a, b = out.get(MODELS[0], {}), out.get(MODELS[1], {})
    out['same_answers'] = [x == y for x, y in zip(a.get('answers', []), b.get('answers', []))]
    OUT.write_text(json.dumps(out, indent=1))
    print(json.dumps({m: dict(prefill={s: x['tok_s'] for s, x in out[m].get('prefill', {}).items()}, decode=out[m].get('decode_tok_s'),
                              task=out[m].get('real_task')) for m in MODELS}, indent=1), 'same answers', out['same_answers'])


if __name__ == '__main__':
    main()
