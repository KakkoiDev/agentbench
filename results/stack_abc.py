#!/usr/bin/env python3
"""A/B/C: which stack should Mini start new web projects with (2026-12-07, owner, after Laravel Go's beta: "wondering if this
would not be the best universal backend for mini (htmx + go is famously a great match)" then "yes queue the A/B/C after
tuning").

The same model (default: Flint 1.1, the star model), the same harness (agentbox, thinking high, best mode), the same app
ladder levels (01 todo, 02 weather; the hidden tests only see HTTP and the page, so they are stack-blind), three stacks:
  A python      FastAPI + Jinja2 + htmx (today's house stack)
  B go          Go stdlib (net/http, html/template) + htmx + samber/lo, samber/mo
  C laravel-go  Laravel Go (beta) views + htmx, from its own skeleton with its AGENTS.md and skills
First benches/app-ladder/stacks.py setup (Go SDK, modules, skeletons: ~0.3 GB the first time, so it runs here, after the
tuning jobs, not before). Writes results/stack-abc/README.md: milestones, hidden tests and minutes per stack and level.
One run per stack: a difference of a milestone or two is within noise; rerun before switching the house stack on it.

    queue: .venv/bin/python results/bench_queue.py add script "results/stack_abc.py" --hold
"""
import argparse, json, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = str(ROOT / '.venv/bin/python')
OUT = ROOT / 'results/stack-abc'
sys.path.insert(0, str(ROOT / 'benches/app-ladder'))
import stacks   # noqa: E402

ORDER = ['python', 'go', 'laravel-go']


def slug(m):
    return m.replace('/', '-').replace(':', '-')


def report(model, levels):
    lines = ['# Stack A/B/C: which stack the model builds web apps best with', '',
             f'Run {time.strftime("%Y-%m-%d %H:%M")} by results/stack_abc.py: {model}, agentbox, thinking high, best mode; '
             'app-ladder levels, hidden tests (stack-blind). One run per stack.', '',
             '| Stack | ' + ' | '.join(f'{l}: milestones | tests | min' for l in levels) + ' |',
             '|---|' + '---|---|---|' * len(levels)]
    for s in ORDER:
        p = ROOT / 'results/app-ladder' / f'{slug(model)}-{s}.json'
        d = json.loads(p.read_text())['levels'] if p.exists() else {}
        cells = []
        for l in levels:
            x = d.get(next((k for k in d if k.startswith(l)), ''), None)
            if not x:
                cells += ['-', '-', '-']
                continue
            ms = x['milestones']
            cells += [f"{sum(1 for p_, n in ms.values() if n and p_ == n)}/{len(ms)}", f"{x['passed']}/{x['total']}", str(round(x['wall_s'] / 60))]
        lines.append(f"| {stacks.STACKS[s]['name']} | " + ' | '.join(cells) + ' |')
    lines += ['', 'Per level details: results/app-ladder/<model>-<stack>.md.']
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'README.md').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', default='flint-1.1:40b-ud-q3_k_xl')
    ap.add_argument('--levels', default='01,02')
    ap.add_argument('--stacks', default=','.join(ORDER))
    a = ap.parse_args()
    stacks.setup()
    levels = a.levels.split(',')
    for s in a.stacks.split(','):
        subprocess.run([PY, 'results/app_ladder.py', a.model, '--levels', a.levels, '--all', '--stack', s], cwd=ROOT)
        report(a.model, levels)


if __name__ == '__main__':
    main()
