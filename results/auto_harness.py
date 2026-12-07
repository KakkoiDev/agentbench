#!/usr/bin/env python3
"""The harness improves itself (asked for on 2026-12-04: "make a harness auto-improving loop, where we pass the basic
tests and then update the harness to try to increase the score and stop after 2 attempts resulting in same or worse
outcome"). Strategy: docs/fast-harness-loop.md.

    auto_harness.py --models MODEL[,MODEL]      (the contenders from fast_loop.py screen)

1. Attempt a0: the contenders on a fixed evaluation set with agentbox's development copy (~/Code/agentbox, branch
   auto-harness): the 16 dev tasks of agentic-v1..v4 (the held-out task of each bench never runs here) and 20
   general-v1 items. Same set every attempt, so scores compare. Score = hidden tests passed / all hidden tests on the
   agentic tasks + general items right / all, averaged over models (each part weighs half).
2. Improve: a digest of every failure (result, stop reasons, tool errors, the failing tests' output) goes to an improver
   (Claude Code, headless, allowed to read and edit ~/Code/agentbox and run its tests, nothing else). It makes one
   focused change; agentbox's tests must pass; this script commits it.
3. The next attempt runs the same set. Better than the best so far: kept. Same or worse (or no change proposed, or its
   tests fail): reverted, a strike. Two strikes in a row: stop.
4. The best harness on the held-out tasks (fast_loop.py heldout), and a report: results/auto-harness/REPORT.md.

The benches reach agentbox through PATH (results/auto-harness/bin/agentbox -> the development copy), so the agentbox
command the owner uses is never touched. One GPU job at a time; mini is paused only while a step runs.
    cd ~/Code/colibri-poc && nohup .venv/bin/python results/auto_harness.py --models inkling-2-mini:26b-a5b-iq3 >> results/auto-harness.out 2>&1 &
"""
import json, os, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fast_loop as L   # noqa: E402

R, RQ, BQ, ROOT, PY = L.R, L.RQ, L.BQ, L.ROOT, L.PY
AB = Path.home() / 'Code/agentbox'
BRANCH = 'auto-harness'
OUT = ROOT / 'results/auto-harness'
STATE = OUT / 'state.json'
os.environ['PATH'] = f"{OUT / 'bin'}:{os.environ['PATH']}"
STRIKES = 2
# time caps from the review of earlier runs (2026-12-04): about twice the 90th percentile of passing Inkling runs
L.CAPS.update({'agentic-v1': 600, 'agentic-v2': 1200, 'agentic-v3': 1800, 'agentic-v4': 2400})


def contenders(models, margin=0.05):
    """From fast_loop.py screen: the best model, and the next one if it is within `margin` of it."""
    rank = []
    for m in models:
        hp = ht = 0
        for b in L.SCREEN:
            for p in L.run_dir(b, m, 'screen').glob('*/result.json'):
                r = json.loads(p.read_text())
                hp, ht = hp + (r.get('hidden_passed') or 0), ht + (r.get('hidden_total') or 0)
        gd = ROOT / 'results' / f"general-v1-{BQ.pi_model(m).replace('/', '-').replace(':', '-')}-fast-screen"
        g = [json.loads(p.read_text()) for p in gd.glob('*/*/result.json')]
        if ht and g:
            rank.append(((hp / ht + sum(1 for x in g if x.get('passed')) / len(g)) / 2, m))
    rank.sort(reverse=True)
    log('screen ranking:', rank)
    return [m for sc, m in rank if sc >= rank[0][0] - margin][:2] if rank else []


def log(*a):
    print(time.strftime('%F %T'), *a, flush=True)


def git(*a, check=True):
    return subprocess.run(['git', *a], cwd=AB, capture_output=True, text=True, check=check).stdout.strip()


def phase(n):
    return f'auto-a{n}'


def run_attempt(n, models):
    for m in models:
        cmds = [L.agentic_cmd(b, m, phase(n), t) for b, ts in L.DEV.items() for t in ts
                if not (L.run_dir(b, m, phase(n)) / t / 'result.json').exists()]
        if cmds:
            L.step(m, f'agentic {phase(n)} ({len(cmds)} tasks)', lambda: L.run_parallel(cmds, f'{RQ.slug(m)}-{phase(n)}'))
        gen = [PY, 'general_bench.py', 'run', '--model', BQ.pi_model(m), '--name', phase(n), '--limit', str(L.GENERAL_LIMIT)]
        L.step(m, f'general {phase(n)}', lambda: subprocess.run(gen, cwd=ROOT, stdout=open(OUT / f'general-{RQ.slug(m)}-{phase(n)}.log', 'w'),
                                                                stderr=subprocess.STDOUT).returncode)


def general_dir(m, n):
    return ROOT / 'results' / f"general-v1-{BQ.pi_model(m).replace('/', '-').replace(':', '-')}-{phase(n)}"


def score(n, models):
    parts = []
    for m in models:
        hp = ht = 0
        for b in L.DEV:
            for p in L.run_dir(b, m, phase(n)).glob('*/result.json'):
                r = json.loads(p.read_text())
                hp, ht = hp + (r.get('hidden_passed') or 0), ht + (r.get('hidden_total') or 0)
        g = [json.loads(p.read_text()) for p in general_dir(m, n).glob('*/*/result.json')]
        gs = sum(1 for x in g if x.get('passed')) / len(g) if g else 0
        parts.append(dict(model=m, agentic=round(hp / ht, 4) if ht else 0, hidden=f'{hp}/{ht}',
                          solved=sum(L.solved(b, m, phase(n)).get(t, False) for b, ts in L.DEV.items() for t in ts),
                          general=round(gs, 4), general_n=len(g)))
    total = round(sum((p['agentic'] + p['general']) / 2 for p in parts) / len(parts), 4)
    return total, parts


def digest(n, models):
    """Every failure of an attempt, short enough to read: what the improver works from."""
    lines = [f'# Failures of attempt {n}\n']
    for m in models:
        for b in L.DEV:
            for p in sorted(L.run_dir(b, m, phase(n)).glob('*/result.json')):
                r = json.loads(p.read_text())
                if r.get('solved'):
                    continue
                d = p.parent
                lines.append(f"## {m} {b}/{d.name}: hidden {r.get('hidden_passed')}/{r.get('hidden_total')}, timed out {r.get('timed_out')}, "
                             f"{r.get('wall_s')} s, {r.get('tool_calls')} tool calls, {r.get('output_tokens')} output tokens")
                lines.append(f"stop reasons: {', '.join(map(str, (r.get('stop_reasons') or [])[-8:]))}")
                errs, custom = [], []
                for raw in (d / 'pi.jsonl').read_text(errors='replace').splitlines() if (d / 'pi.jsonl').exists() else []:
                    try:
                        e = json.loads(raw)
                    except ValueError:
                        continue
                    t = e.get('type', '')
                    if t == 'tool_execution_end' and e.get('isError'):
                        errs.append(f"{e.get('toolName')}: {json.dumps(e.get('result'))[:200]}")
                    elif 'retry' in t or 'error' in t:
                        errs.append(f'{t}: {json.dumps(e)[:200]}')
                    elif t == 'message_end' and (e.get('message') or {}).get('role') == 'custom':
                        custom.append(str((e['message'].get('content')))[:160])
                if errs:
                    lines += ['tool and pi errors (last 6):', *[f'  - {x}' for x in errs[-6:]]]
                if custom:
                    lines += ['harness notes sent:', *[f'  - {x}' for x in custom[-4:]]]
                if (d / 'hidden.txt').exists():
                    lines += ['failing hidden tests (end):', '```', (d / 'hidden.txt').read_text(errors='replace')[-1200:], '```']
                lines.append(f'full run: {d}\n')
        for p in sorted(general_dir(m, n).glob('*/*/result.json')):
            r = json.loads(p.read_text())
            if not r.get('passed'):
                lines.append(f"## {m} general {p.parent.parent.name}/{p.parent.name}: {r.get('detail', '')[:200]} "
                             f"(timed out {r.get('timed_out')}, {r.get('wall_s')} s, {r.get('tools')} tools) - {p.parent}")
    text = '\n'.join(lines)
    (OUT / f'digest-a{n}.md').write_text(text)
    return text


IMPROVER = """You improve agentbox, a harness for the pi coding agent (this folder: extensions under extensions/, the
command in bin/agentbox.mjs, tests under test/ and each extension's test/). Local models run benchmarks through it; the
goal is a higher score on the same tasks next time. The failures of the last attempt are in {digest} (each lists the full
run folder: pi.jsonl has every event, workspace/ the files, hidden.txt the hidden tests' output; read what you need).

What was tried before and what it scored:
{history}

Make ONE focused change to the harness that addresses the most common failure cause you find (a harness problem: tool
errors, loops, overthinking, never writing files, stopping early, lost context, missing guidance), not a change for one
task's content: the tasks must never be named or hinted at (held-out tasks check that the change generalizes). Prefer
small, general changes: a rule in a profile, a note at the right moment, a fix in an extension. Do not undo changes that
were kept. Edit only files in this folder; the run folders are evidence, never change them. Add or update a test for it, run `npm test` (it must pass), and do not commit (the loop does). Finish with
one line starting "CHANGE:" saying what you changed and which failures it targets. If you find no harness cause, change
nothing and finish with "CHANGE: none"."""


def improve(n, state):
    hist = '\n'.join(f"- a{a['n']}: score {a['score']} ({a['verdict']}){': ' + a['change'] if a.get('change') else ''}" for a in state['attempts'])
    prompt = IMPROVER.format(digest=OUT / f'digest-a{n}.md', history=hist or '- none yet (a0 is the baseline)')
    log('improver start')
    # edits only inside agentbox (permission rules; anything else is refused in -p mode); the runs are read, never changed
    r = subprocess.run(['claude', '-p', prompt, '--add-dir', str(ROOT / 'results'),
                        '--allowedTools', 'Read,Grep,Glob,Edit(~/Code/agentbox/**),Write(~/Code/agentbox/**),Bash(npm test:*),'
                        'Bash(node --test:*),Bash(git diff:*),Bash(git status:*)'],
                       cwd=AB, capture_output=True, text=True, timeout=3600)
    (OUT / f'improver-a{n + 1}.log').write_text(r.stdout + '\n--- stderr\n' + r.stderr)
    change = next((l.split(':', 1)[1].strip() for l in reversed(r.stdout.splitlines()) if l.startswith('CHANGE:')), 'none')
    log('improver end:', change)
    if change.lower() == 'none' or not git('status', '--porcelain'):
        git('checkout', '--', '.', check=False)
        return None
    t = subprocess.run(['npm', 'test'], cwd=AB, capture_output=True, text=True)
    if t.returncode:
        log('agentbox tests fail: change dropped')
        git('checkout', '--', '.', check=False); git('clean', '-fd', 'extensions', 'test', check=False)
        return None
    git('add', '-A')
    git('commit', '-q', '-m', f'auto-harness a{n + 1}: {change}\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01MMzzHSGjhPnmLyjXfFdzE7')
    return change


def main():
    a = sys.argv[1:]
    models = a[a.index('--models') + 1].split(',') if '--models' in a else []
    if models == ['auto']:   # the screen's best (and a close second)
        models = contenders([m for m in R.CORE + [R.Q3, R.Q3P] if m in R.smoke_ok()])
    if not models:
        sys.exit(__doc__)
    OUT.mkdir(parents=True, exist_ok=True)
    if git('branch', '--show-current') != BRANCH:
        if git('status', '--porcelain'):
            sys.exit(f'{AB} has uncommitted changes: commit or stash them first')
        git('checkout', '-B', BRANCH) if BRANCH not in git('branch', '--list', BRANCH) else git('checkout', BRANCH)
    state = json.loads(STATE.read_text()) if STATE.exists() else dict(models=models, attempts=[], best=None, strikes=0)
    if state['attempts'] and state['attempts'][-1].get('verdict') == 'pending':
        state['attempts'].pop()   # resume an attempt that was cut: it runs again (its finished tasks are kept)
    n = len([x for x in state['attempts'] if isinstance(x['n'], int)])
    while True:
        state['attempts'].append(dict(n=n, verdict='pending', commit=git('rev-parse', 'HEAD'), change=state.get('next_change')))
        STATE.write_text(json.dumps(state, indent=1))
        log('attempt', n, 'harness', state['attempts'][-1]['commit'][:8])
        run_attempt(n, models)
        s, parts = score(n, models)
        cur = state['attempts'][-1]
        cur.update(score=s, parts=parts)
        best = state['best']
        if best is None or s > best['score']:
            cur['verdict'] = 'baseline' if best is None else 'kept'
            state['best'], state['strikes'] = dict(n=n, score=s, commit=cur['commit']), 0
        else:
            cur['verdict'] = 'reverted'
            state['strikes'] += 1
            git('reset', '-q', '--hard', best['commit'])
        log('attempt', n, 'score', s, cur['verdict'], json.dumps(parts))
        STATE.write_text(json.dumps(state, indent=1))
        if state['strikes'] >= STRIKES:
            log(f'{STRIKES} attempts without a gain: stop')
            break
        digest(state['best']['n'], models)   # the improver works from the best harness's failures
        change = None
        while not change and state['strikes'] < STRIKES:
            change = improve(state['best']['n'], state)
            if not change:   # nothing proposed (or its tests failed): a strike, and ask again from the same best
                state['strikes'] += 1
                state['attempts'].append(dict(n=f'{n + 1}-none', verdict='no change', score=None))
                log('no usable change: strike', state['strikes'])
                STATE.write_text(json.dumps(state, indent=1))
        if not change:
            break
        state['next_change'] = change
        STATE.write_text(json.dumps(state, indent=1))
        n += 1
    # the best harness on the held-out tasks
    git('reset', '-q', '--hard', state['best']['commit'])
    for m in models:
        L.model_phase(m, f"auto-heldout-a{state['best']['n']}", 'heldout')
    report(state, models)
    log('AUTO_HARNESS_DONE')


def report(state, models):
    lines = ['# Harness auto-improvement\n', f"Models: {', '.join(models)}. Branch {BRANCH} of ~/Code/agentbox.\n",
             '| Attempt | Change | Score | Verdict | Per model |', '|---|---|---|---|---|']
    for a in state['attempts']:
        if a['verdict'] == 'no change':
            lines.append(f"| a{a['n']} | none proposed (or its tests failed) | - | strike | |")
            continue
        per = '; '.join(f"{p['model'].split('/')[-1]}: agentic {p['hidden']} ({p['solved']}/16 solved), general {p['general']}" for p in a.get('parts', []))
        lines.append(f"| a{a['n']} | {a.get('change') or ('baseline' if a['n'] == 0 else '-')} | {a.get('score')} | {a['verdict']} | {per} |")
    lines.append(f"\nBest: a{state['best']['n']} ({state['best']['commit'][:8]}), score {state['best']['score']}.")
    for m in models:
        h = {b: L.solved(b, m, f"auto-heldout-a{state['best']['n']}") for b in L.BENCHES}
        lines.append(f"Held-out tasks with the best harness, {m}: " + ', '.join(f"{t}: {'pass' if ok else 'fail'}" for v in h.values() for t, ok in v.items()))
    (OUT / 'REPORT.md').write_text('\n'.join(lines) + '\n')


if __name__ == '__main__':
    main()
