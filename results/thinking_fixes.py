#!/usr/bin/env python3
"""Inkling 2 Mini's self-doubt: every fix side by side, to find the best (2026-12-07, owner: "How could we fix the self-doubt
in the Inkling model? Check if this issue was fixed by anyone." then "test all the thinking fixes ... I want to find the
optimal solution").

The candidates, each against the build it changes (same quantization, so only the fix differs):
  GGUF IQ3_S (GSQ-RCO), Ollama:  inkling-2-mini:26b-a5b-iq3 (base), swift-inkling-2-mini (ukisai, retrained, -58.6% thinking
                                 claimed), caveling-2-mini (caveman-so, -42.6% reasoning tokens at 101% accuracy claimed),
                                 prime-inkling-2-mini (nokeep Prime v1.1, LoRA merged: decisive thinking, fewer loops)
  MLX 3-bit, mlx-vlm:            mlxvlm/inkling-2-mini-mlx-3bit (base), -nowait (doubt words held back), -steer (steered away from
                                 deliberating), -antiloop (Chris0105 AntiLoop v3 LoRA on attention)
Stage 1 is the quick check (benches/quick_check.py, queued separately): smarts, answer tokens and time per answer.
Stage 2 (this script): the tasks Inkling loses to overthinking, with agentbox (its thinking-budget and ship-first rules on),
thinking high, best mode:
  agentic-v4  calc-evaluator, ics-recurrence, json-patch   (the overthink bench: base 2/3)
  agentic-v5  the 8 the 4-bit failed: bowling, forth, go-counting, pov, react, rest-api, wordy, zipper
  agentic-v6  regex-engine, sheet-bugfix, toml-errors      (where it thinks for 25 minutes and barely acts)
--auto: the two bases plus the best 3 fixes of stage 1 (smarts + 2 x agent + recall, then fewer answer tokens).
Writes results/thinking-fixes.md and .json.

    queue: .venv/bin/python results/bench_queue.py add script "results/thinking_fixes.py --auto"
"""
import argparse, json, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = str(ROOT / '.venv/bin/python')
OUT = ROOT / 'results/thinking-fixes'
BASES = ['inkling-2-mini:26b-a5b-iq3', 'mlxvlm/inkling-2-mini-mlx-3bit']
FIXES = ['swift-inkling-2-mini:26b-a5b-iq3', 'caveling-2-mini:26b-a5b-iq3', 'prime-inkling-2-mini:26b-a5b-iq3',
         'mlxvlm/inkling-2-mini-mlx-3bit-nowait', 'mlxvlm/inkling-2-mini-mlx-3bit-steer', 'mlxvlm/inkling-2-mini-mlx-3bit-antiloop']
BASE_OF = {f: BASES[1] if f.startswith('mlxvlm/') else BASES[0] for f in FIXES}
TASKS = {'agentic-v4': ['calc-evaluator', 'ics-recurrence', 'json-patch'],
         'agentic-v5': ['bowling', 'forth', 'go-counting', 'pov', 'react', 'rest-api', 'wordy', 'zipper'],
         'agentic-v6': ['regex-engine', 'sheet-bugfix', 'toml-errors']}


def slug(m):
    return m.replace('/', '-').replace(':', '-')


def quick(m):
    p = ROOT / 'results/quick-check' / f'{slug(m)}.json'
    return json.loads(p.read_text()) if p.exists() else None


def pick_auto():
    scored = []
    for f in FIXES:
        q = quick(f)
        if not q or 'score' not in q:
            print(f'{f}: no quick check yet, left out', flush=True)
            continue
        s = q['score']
        scored.append(((s['smarts'] + 2 * s['agent'] + s['recall']), -(s.get('mean_answer_tokens') or 1e9), f))
    best = [f for *_, f in sorted(scored, reverse=True)[:3]]
    return [b for b in BASES if any(BASE_OF[f] == b for f in best)] + best


def run(model, bench, only):
    pi_model = model if model.split('/')[0] in ('mlxvlm', 'mlxlm', 'llamacpp') else f'ollama/{model}'
    name = f'{slug(model)}-thinkfix'
    cmd = [PY, 'results/quiet_run.py', model, '--', PY, 'agent_bench.py', 'run', '--bench', bench, '--name', name, '--model', pi_model,
           '--thinking', 'high', '--mode', 'best', '--harness', 'agentbox', '--only', ','.join(only), '--timeout', '3600']
    print(' '.join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT)
    rows = []
    for t in only:
        p = ROOT / 'results' / f'{bench}-{name}' / t / 'result.json'
        r = json.loads(p.read_text()) if p.exists() else {}
        rows.append(dict(task=t, solved=bool(r.get('solved')), passed=r.get('hidden_passed') or 0, total=r.get('hidden_total') or 0,
                         wall_s=r.get('wall_s') or 0, out_tokens=r.get('output_tokens') or 0, tools=r.get('tool_calls') or 0,
                         timed_out=bool(r.get('timed_out'))))
    return rows


def report(res):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'results.json').write_text(json.dumps(res, indent=1))
    lines = ['# Thinking fixes for Inkling 2 Mini: who overthinks less and solves more', '',
             f'Run {time.strftime("%Y-%m-%d %H:%M")} by results/thinking_fixes.py (agentbox, thinking high, best mode). '
             'Each fix is compared with the base build it changes. Quick-check columns from results/quick-check.', '',
             '| Model | v4 solved | v5 solved | v6 tests | All tests | Time (min) | Output tokens | Tool calls | Quick: smarts | Quick: tokens/answer |',
             '|---|---|---|---|---|---|---|---|---|---|']
    for m, r in res.items():
        def tot(b, k): return sum(x[k] for x in r.get(b, []))
        q = (quick(m) or {}).get('score', {})
        allp = sum(tot(b, 'passed') for b in TASKS); allt = sum(tot(b, 'total') for b in TASKS)
        lines.append(f"| {m}{' (base)' if m in BASES else ''} | {tot('agentic-v4', 'solved')}/{len(TASKS['agentic-v4'])} | "
                     f"{tot('agentic-v5', 'solved')}/{len(TASKS['agentic-v5'])} | {tot('agentic-v6', 'passed')}/{tot('agentic-v6', 'total')} | "
                     f"{allp}/{allt} | {round(sum(tot(b, 'wall_s') for b in TASKS) / 60)} | {sum(tot(b, 'out_tokens') for b in TASKS)} | "
                     f"{sum(tot(b, 'tools') for b in TASKS)} | {q.get('smarts', '-')}/{q.get('of', 12)} | {q.get('mean_answer_tokens', '-')} |")
    (OUT / 'README.md').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('models', nargs='*')
    ap.add_argument('--auto', action='store_true')
    a = ap.parse_args()
    models = pick_auto() if a.auto else (a.models or BASES + FIXES)
    print('models:', models, flush=True)
    res = json.loads((OUT / 'results.json').read_text()) if (OUT / 'results.json').exists() else {}
    sys.path.insert(0, str(ROOT / 'benches'))
    import local_engines
    for m in models:
        stop = local_engines.serve(m) if m.split('/')[0] in ('mlxvlm', 'mlxlm', 'llamacpp') else None
        try:
            res[m] = {b: run(m, b, t) for b, t in TASKS.items()}
        finally:
            if stop:
                stop()
        report(res)


if __name__ == '__main__':
    main()
