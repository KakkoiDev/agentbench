#!/usr/bin/env python3
"""Speculative decoding for the MLX 3-bit Inkling: the DSpark drafter bundled with the model (mtp.safetensors, 0.64 GB,
mlx-vlm's inkling2_dspark run as dflash) drafts N tokens a round and the model checks them in one pass (2026-12-06,
owner: "do 2 3 4"; docs/inkling-3bit-mlx.md). The model's answers keep the same distribution; only speed should change.
Reported elsewhere: a gain on code at short prompts, little or a loss at long thinking prompts (acceptance falls).

Serves the plain build and -dspark4/5/8 (benches/local_engines.py) and measures writing speed (tok/s, prompt reading
taken out, from the server's log) on three kinds of request, each at the model's own temperature (1.0) and at 0:
  write  - a short prompt, ~600 tokens of new Python
  edit   - 16k tokens of code, then "rewrite this file with docstrings" (much is copied: drafts should land)
  think  - reasoning on, a small algorithm problem, up to 2000 tokens
then one real agent task (agentic-v1 bugfix-inventory, thinking high, agentbox): solved, wall time.

    cd ~/Code/colibri-poc && .venv/bin/python benches/general/spec_check.py [VARIANT ...]   -> results/spec-check.json
"""
import json, sys, time, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kv_check as K   # noqa: E402  (serving, the server's log, the real task)

LE, ROOT = K.LE, K.ROOT
BASE = K.BASE
VARIANTS = sys.argv[1:] or [BASE, BASE + '-dspark4', BASE + '-dspark5', BASE + '-dspark8']
OUT = ROOT / 'results/spec-check.json'
EDIT_FILE = ROOT / 'benches/general/apc_check.py'
REQUESTS = {
    'write': ('Write a Python module `ratelimit.py`: a token-bucket rate limiter class with refill by elapsed time, '
              'a decorator that applies it to functions, and thread safety. Code only.', 900, 'none'),
    'edit': (K.corpus(int(16_000 * 2.7)) + f'\n\n# ===== the file to rewrite =====\n{EDIT_FILE.read_text()}\n\n'
             'Rewrite the last file above in full, adding a docstring to every function. Output only the code.', 1800, 'none'),
    'think': ('Find the length of the longest substring of a string with at most k distinct characters. Explain the '
              'algorithm, prove its complexity, then give a Python function and three tests.', 2000, 'high'),
}


def ask(model, content, max_tokens, effort, temperature):
    body = dict(model=LE.MODELS[model].get('id', model.split('/', 1)[1]), messages=[{'role': 'user', 'content': content}],
                max_tokens=max_tokens, reasoning_effort=effort, **({} if temperature is None else {'temperature': temperature}))
    req = urllib.request.Request('http://127.0.0.1:8098/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    t = time.time()
    with urllib.request.urlopen(req, timeout=1800) as r:
        out = json.load(r)
    return out.get('usage') or {}, time.time() - t


def measure(model):
    stop = LE.serve(model)
    log = LE.LOGS / f"{model.replace('/', '-')}.log"
    res = dict(model=model, args=LE.MODELS[model].get('args', []), speed={})
    try:
        res['idle_gb'] = K.footprint_gb(K.server_pid())
        for name, (content, max_tokens, effort) in REQUESTS.items():
            for temp in (None, 0):
                start = log.stat().st_size
                try:
                    usage, wall = ask(model, content, max_tokens, effort, temp)
                except Exception as e:
                    res['speed'][f'{name} t={temp or 1}'] = dict(error=str(e)[:300])
                    continue
                pre = sum(p['seconds'] for p in K.prefill_s(log, start))
                toks = usage.get('completion_tokens') or 0
                res['speed'][f'{name} t={1 if temp is None else 0}'] = dict(tokens=toks, tok_s=round(toks / max(0.1, wall - pre), 1),
                                                                            wall_s=round(wall, 1), prefill_s=round(pre, 1))
                print(model, name, temp, res['speed'][f'{name} t={1 if temp is None else 0}'], flush=True)
    finally:
        stop()
    res['real_task'] = K.real_task(model)
    return res


def main():
    out = json.loads(OUT.read_text()) if OUT.exists() else {}
    for v in VARIANTS:
        try:
            out[v] = measure(v)
        except Exception as e:
            out[v] = dict(model=v, error=str(e)[:500])
        out[v]['when'] = time.strftime('%Y-%m-%d %H:%M')
        OUT.write_text(json.dumps(out, indent=1))
    for v in VARIANTS:
        r = out[v]
        print(v, {k: x.get('tok_s', x.get('error')) for k, x in r.get('speed', {}).items()}, 'task', r.get('real_task'), r.get('error', ''))


if __name__ == '__main__':
    main()
