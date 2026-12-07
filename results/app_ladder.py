#!/usr/bin/env python3
"""The app ladder for one model (2026-12-07, owner: "coding projects in increasing order of difficulty ... so that we know
exactly where the model stops working on long term tasks, how we could improve the harness ... only most promising models
go through the extended benching").

Runs benches/app-ladder's levels in order (todo, weather, CLI, REST API, shop; legacy separately) with agentbox, thinking
high, best mode (each level's own time limit), and stops after two levels in a row where fewer than half the milestones
were reached (--all runs every level). Then writes results/app-ladder/<model>.md: per level the milestones reached, where
it broke, and signs of why (timed out, stopped early with time left, never started the app, crashed, few tool calls, huge
thinking), which point to the harness fix to try; and the table of every model in results/app-ladder/README.md.

    queue: .venv/bin/python results/bench_queue.py add script "results/app_ladder.py MODEL [--all] [--levels 01,02] [--harness agentbox] [--stack go]"
--stack python|go|laravel-go: build with that stack (benches/app-ladder/stacks.py; results/stack_abc.py compares them);
the report is then results/app-ladder/<model>-<stack>.md.
Who goes on it: a model that leads the quick check or the screen, or one the owner holds (docs/model-playbook.md).
"""
import argparse, json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = str(ROOT / '.venv/bin/python')
OUT = ROOT / 'results/app-ladder'
sys.path.insert(0, str(ROOT / 'benches/app-ladder'))
import tasks as L   # noqa: E402


def slug(model):
    return model.replace('/', '-').replace(':', '-')


def run_level(model, level, harness, name, stack=None):
    pi_model = model if model.split('/')[0] in ('mlxvlm', 'mlxlm', 'llamacpp') else f'ollama/{model.removeprefix("ollama/")}'
    cmd = [PY, 'results/quiet_run.py', model, '--', PY, 'agent_bench.py', 'run', '--bench', 'app-ladder', '--name', name, '--model', pi_model,
           '--thinking', 'high', '--mode', 'best', '--harness', harness, '--only', level, '--timeout', str(L.TASKS[level]['timeout'])]
    print(' '.join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, env=dict(os.environ, LADDER_STACK=stack or 'any'))
    d = ROOT / 'results' / f'app-ladder-{name}' / level
    r = json.loads((d / 'result.json').read_text()) if (d / 'result.json').exists() else {}
    hidden = (d / 'hidden.txt').read_text(errors='replace') if (d / 'hidden.txt').exists() else ''
    return d, r, hidden


def why(r, hidden, limit):
    """Signs of why a level stopped short, each with the harness idea it points to."""
    s = []
    if r.get('timed_out'):
        s.append(f"ran out of time ({round(r.get('wall_s', 0) / 60)} of {limit // 60} min): speed (drafter, prefix cache), less thinking, or a longer limit")
    elif r.get('wall_s', 0) < limit * 0.5 and not r.get('solved'):
        s.append(f"stopped early with time left ({round(r.get('wall_s', 0) / 60)} of {limit // 60} min): keep-going / a todo list it must finish (build mode)")
    if 'no start.sh' in hidden or "no expense at" in hidden:
        s.append('never delivered the entry point the contract asks for: a final check step that runs the contract (build mode FINAL)')
    if 'start.sh exited' in hidden or 'did not listen' in hidden:
        s.append('the app does not start: run the app before finishing (a smoke step in the harness)')
    if (r.get('tool_calls') or 0) < 10:
        s.append(f"few tool calls ({r.get('tool_calls')}): the model planned or thought instead of acting")
    if (r.get('output_tokens') or 0) > 200_000:
        s.append(f"very long output ({r.get('output_tokens')} tokens): overthinking; thinking budget or a shorter-thinking build")
    if r.get('errors'):
        s.append(f"tool errors: {str(r['errors'])[:200]}")
    return s


def report_model(model, rows, stack=None):
    key = slug(model) + (f'-{stack}' if stack else '')
    lines = [f'# App ladder: {model}' + (f' (stack: {stack})' if stack else ''), '', f'Run {time.strftime("%Y-%m-%d %H:%M")}. Hidden tests per milestone; a milestone is reached when all its tests pass.', '']
    for level, res in rows:
        t = L.TASKS[level]
        ms = res['milestones']
        reached = [m for m, (p, n) in ms.items() if n and p == n]
        broke = next((m for m, (p, n) in ms.items() if not (n and p == n)), None)
        lines += [f"## {level}: {t['title']}: {len(reached)}/{len(ms)} milestones, {res['passed']}/{res['total']} tests, "
                  f"{round(res['wall_s'] / 60)} min", '']
        for m, desc in t.get('milestones', {}).items():
            p, n = ms.get(m, (0, 0))
            lines.append(f"- {'[x]' if n and p == n else '[ ]'} {m} {desc} ({p}/{n})")
        if broke:
            lines += ['', f'Broke at **{broke}**. Signs: ' + ('; '.join(res['why']) or 'none recorded') + '.']
        lines += ['', f"Run: `{res['dir']}`", '']
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f'{key}.md').write_text('\n'.join(lines) + '\n')
    (OUT / f'{key}.json').write_text(json.dumps(dict(model=model + (f' [{stack}]' if stack else ''), stack=stack, when=time.strftime('%Y-%m-%d %H:%M'), levels=dict(rows)), indent=1))


def report_all():
    rows = []
    for p in sorted(OUT.glob('*.json')):
        d = json.loads(p.read_text())
        cells = []
        for level in L.TASKS:
            x = d['levels'].get(level)
            if not x:
                cells.append('-')
                continue
            ms = x['milestones']
            cells.append(f"{sum(1 for p_, n in ms.values() if n and p_ == n)}/{len(ms)}")
        rows.append(f"| {d['model']} | " + ' | '.join(cells) + f" | {d['when']} |")
    head = '| Model | ' + ' | '.join(L.TASKS) + ' | Run |'
    (OUT / 'README.md').write_text('# App ladder: milestones reached per level\n\nresults/app_ladder.py; details in each model\'s .md.\n\n'
                                   + head + '\n|' + '---|' * (len(L.TASKS) + 2) + '\n' + '\n'.join(rows) + '\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('model')
    ap.add_argument('--levels', default='')
    ap.add_argument('--all', action='store_true', help='run every level, even after two weak ones')
    ap.add_argument('--harness', default='agentbox')
    ap.add_argument('--stack', default=None, help='python, go or laravel-go (default: any stack, the model picks)')
    a = ap.parse_args()
    levels = [l for l in L.TASKS if not a.levels or any(l.startswith(x) for x in a.levels.split(','))]
    if not a.levels:
        levels = [l for l in levels if L.TASKS[l].get('kind') != 'legacy'] + [l for l in levels if L.TASKS[l].get('kind') == 'legacy']
    stop = None
    if a.model.split('/')[0] in ('mlxvlm', 'mlxlm', 'llamacpp'):   # the server runs for the whole ladder
        sys.path.insert(0, str(ROOT / 'benches'))
        import local_engines
        stop = local_engines.serve(a.model)
    rows, weak = [], 0
    try:
        for level in levels:
            name = f'{slug(a.model)}-{a.harness}{"-" + a.stack if a.stack else ""}-{time.strftime("%Y%m%d")}'
            d, r, hidden = run_level(a.model, level, a.harness, name, a.stack)
            ms = L.milestones(L.TASKS[level], hidden)
            rows.append((level, dict(milestones=ms, passed=r.get('hidden_passed') or 0, total=r.get('hidden_total') or 0,
                                     wall_s=r.get('wall_s') or 0, why=why(r, hidden, L.TASKS[level]['timeout']), dir=str(d.relative_to(ROOT)))))
            report_model(a.model, rows, a.stack)
            reached = sum(1 for p, n in ms.values() if n and p == n)
            weak = weak + 1 if reached < len(ms) / 2 else 0
            print(f'{level}: {reached}/{len(ms)} milestones', flush=True)
            if weak >= 2 and not a.all and L.TASKS[level].get('kind') != 'legacy':
                print('two weak levels in a row: stopping (the legacy level still runs)', flush=True)
                for rest in [l for l in levels[levels.index(level) + 1:] if L.TASKS[l].get('kind') == 'legacy']:
                    d, r, hidden = run_level(a.model, rest, a.harness, name, a.stack)
                    rows.append((rest, dict(milestones=L.milestones(L.TASKS[rest], hidden), passed=r.get('hidden_passed') or 0,
                                            total=r.get('hidden_total') or 0, wall_s=r.get('wall_s') or 0,
                                            why=why(r, hidden, L.TASKS[rest]['timeout']), dir=str(d.relative_to(ROOT)))))
                    report_model(a.model, rows, a.stack)
                break
    finally:
        if stop:
            stop()
    report_all()


if __name__ == '__main__':
    main()
