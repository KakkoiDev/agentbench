#!/usr/bin/env python3
"""DFlash2 drafting for Inkling 2 under llama.cpp (2026-12-07, owner: "RadixArk Qwen4-Dflash2 ... Try to apply that technique
to Inkling 2"). A DFlash2 drafter for Inkling already exists (incoai/Inkling-2-Mini-DFlash2, Apache-2.0; GGUF Q8_0 from
maternion/Inkling-2-Mini-DFlash2-GGUF) and llama.cpp master runs it (PR #33073, --spec-type draft-dflash2). DFlash2 drafts a
whole block in one pass and picks among the top candidates per position; the model checks the block, so answers keep the
same distribution and only speed should change. Also n-gram prompt-lookup drafting (ngram-mod), which suits code edits.

Same requests as spec_check.py (write / edit 16k / think, each at temperature 1 and 0) on llama-server; writing speed from the
server's own timings, drafts accepted / drafted; then one real agent task (agentic-v1 bugfix-inventory, agentbox, thinking high).

    queue: results/bench_queue.py add script "benches/general/dflash2_check.py [MODEL ...]"   -> results/dflash2-check.json
"""
import json, sys, time, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kv_check as K   # noqa: E402  (serving, the real task)
sys.argv, _args = sys.argv[:1], sys.argv[1:]
import spec_check as S   # noqa: E402  (the same requests)

LE, ROOT = K.LE, K.ROOT
BASE = 'llamacpp/inkling-2-mini-iq3'
MODELS = _args or [BASE, BASE + '-dflash2', BASE + '-ngram']
OUT = ROOT / 'results/dflash2-check.json'


def ask(model, content, max_tokens, effort, temperature):
    body = dict(model=model.split('/', 1)[1], messages=[{'role': 'user', 'content': content}], max_tokens=max_tokens,
                reasoning_effort=effort, **({} if temperature is None else {'temperature': temperature}))
    req = urllib.request.Request('http://127.0.0.1:8099/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    t = time.time()
    with urllib.request.urlopen(req, timeout=1800) as r:
        out = json.load(r)
    tm = out.get('timings') or {}
    return dict(tok_s=round(tm.get('predicted_per_second') or 0, 1), tokens=tm.get('predicted_n'), prompt_s=round((tm.get('prompt_ms') or 0) / 1000, 1),
                drafted=tm.get('draft_n'), accepted=tm.get('draft_n_accepted'), wall_s=round(time.time() - t, 1))


def measure(model):
    stop = LE.serve(model)
    res = dict(model=model, requests={})
    try:
        ask(model, 'Say hi.', 20, 'none', 0)   # warm-up
        for name, (content, max_tokens, effort) in S.REQUESTS.items():
            for temp in (None, 0):
                key = f"{name} t={'default' if temp is None else temp}"
                try:
                    res['requests'][key] = ask(model, content, max_tokens, effort, temp)
                except Exception as e:
                    res['requests'][key] = dict(error=str(e)[:300])
                print(model, key, res['requests'][key], flush=True)
    finally:
        stop()
    res['real_task'] = K.real_task(model)
    return res


def main():
    out = json.loads(OUT.read_text()) if OUT.exists() else {}
    for m in MODELS:
        try:
            out[m] = measure(m)
        except Exception as e:
            out[m] = dict(model=m, error=str(e)[:500])
        out[m]['when'] = time.strftime('%Y-%m-%d %H:%M')
        OUT.write_text(json.dumps(out, indent=1))
    for m in MODELS:
        r = out[m]
        print(m, {k: v.get('tok_s') for k, v in r.get('requests', {}).items()}, 'task', r.get('real_task'), r.get('error', ''))


if __name__ == '__main__':
    main()
