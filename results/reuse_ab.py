#!/usr/bin/env python3
"""agentbox build mode with and without its REUSE step, on the app ladder (2026-12-07, owner: "Every time there's a
feature to be done, you should first look online if someone else did not solve it and get that solution"; does the REUSE
step - kits, then libraries online, a choice per need, judged - make the build better or only slower?).

Arm reuse:   --harness agentbox-build          (EXPLORE, REUSE, PLAN, RED/GREEN/REFACTOR per todo, FINAL)
Arm noreuse: --harness agentbox-build-noreuse  (the same with AGENTBOX_BUILD_REUSE=0: no REUSE step)
Levels: 01-todo (a NEW project: the house stack, the kits) and 06-legacy (a LEGACY project: its own practices).
Same model, thinking high, best mode, each level's own time limit. agentbox is the development copy on branch
stack-reuse (~/Code/agentbox-stack-reuse), first on PATH. Writes results/reuse-ab.md: hidden tests and milestones per
arm and level, wall time.

    queue: .venv/bin/python results/bench_queue.py add script results/reuse_ab.py [MODEL]
    check: .venv/bin/python results/reuse_ab.py --dry-run [MODEL]   (prints the command lines, runs nothing)
"""
import json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = str(ROOT / '.venv/bin/python')
ARGS = [a for a in sys.argv[1:] if a != '--dry-run']
DRY = '--dry-run' in sys.argv[1:]
MODEL = ARGS[0] if ARGS else 'mlxvlm/inkling-2-mini-mlx-3bit'
SLUG = MODEL.replace(':', '-').replace('/', '-')
ARMS = {'reuse': 'agentbox-build', 'noreuse': 'agentbox-build-noreuse'}
LEVELS = ['01-todo', '06-legacy']
AGENTBOX = Path.home() / 'Code/agentbox-stack-reuse/bin/agentbox.mjs'
BIN = ROOT / 'results/reuse-ab/bin'   # `agentbox` here points at the stack-reuse worktree
OUT = ROOT / 'results/reuse-ab.md'
sys.path.insert(0, str(ROOT / 'benches/app-ladder'))
import tasks as L   # noqa: E402


def put_agentbox_first():
    BIN.mkdir(parents=True, exist_ok=True)
    link = BIN / 'agentbox'
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(AGENTBOX)
    os.environ['PATH'] = f"{BIN}:{os.environ['PATH']}"


def name(arm):
    return f'{SLUG}-build-{arm}-r1'


def command(arm, level):
    pi_model = MODEL if MODEL.split('/')[0] in ('mlxvlm', 'mlxlm', 'llamacpp') else f'ollama/{MODEL.removeprefix("ollama/")}'
    return [PY, 'results/quiet_run.py', MODEL, '--', PY, 'agent_bench.py', 'run', '--bench', 'app-ladder', '--name', name(arm),
            '--model', pi_model, '--thinking', 'high', '--mode', 'best', '--harness', ARMS[arm], '--only', level,
            '--timeout', str(L.TASKS[level]['timeout'])]


def result(arm, level):
    d = ROOT / 'results' / f'app-ladder-{name(arm)}' / level
    r = json.loads((d / 'result.json').read_text()) if (d / 'result.json').exists() else {}
    hidden = (d / 'hidden.txt').read_text(errors='replace') if (d / 'hidden.txt').exists() else ''
    reuse = None   # what the REUSE step chose (the build's state, when the workspace kept it)
    for st in (d / 'workspace/.agentbox/build/state.json', d / 'state.json'):
        if st.exists():
            try:
                needs = (json.loads(st.read_text()).get('reuse') or {}).get('needs') or []
                reuse = [f"{n.get('need', '?')[:40]}: {(n.get('choice') or {}).get('kind')}" for n in needs]
            except ValueError:
                pass
            break
    return r, (L.milestones(L.TASKS[level], hidden) if hidden else {}), reuse


def write_report():
    lines = [f'# REUSE on and off, agentbox build mode on the app ladder ({MODEL})', '',
             'Arms: `reuse` = --harness agentbox-build; `noreuse` = --harness agentbox-build-noreuse (AGENTBOX_BUILD_REUSE=0).',
             'Thinking high, best mode, each level\'s own time limit; agentbox from branch stack-reuse.', '',
             '| level | arm | hidden tests | milestones reached | milestones | wall | tools | timed out |', '|---|---|---|---|---|---|---|---|']
    notes = []
    for level in LEVELS:
        for arm in ARMS:
            r, ms, reuse = result(arm, level)
            if not r:
                lines.append(f'| {level} | {arm} | no result | | | | | |')
                continue
            reached = sum(1 for p, t in ms.values() if t and p == t)
            detail = ', '.join(f'{m} {p}/{t}' for m, (p, t) in sorted(ms.items()))
            lines.append(f"| {level} | {arm} | {r.get('hidden_passed')}/{r.get('hidden_total')} | {reached}/{len(ms)} | {detail} | "
                         f"{round((r.get('wall_s') or 0) / 60)} min | {r.get('tool_calls')} | {'yes' if r.get('timed_out') else 'no'} |")
            if reuse:
                notes.append(f'- {level} ({arm}) REUSE chose: ' + '; '.join(reuse))
    lines += ['', *notes] if notes else []
    OUT.write_text('\n'.join(lines) + '\n')
    print(OUT.read_text(), flush=True)


def steps():
    for level in LEVELS:   # one level in both arms before the next, so a stopped queue still leaves a comparison
        for arm in ARMS:
            cmd = command(arm, level)
            print(' '.join(cmd), flush=True)
            if not DRY:
                subprocess.run(cmd, cwd=ROOT)
    if not DRY:
        write_report()


def main():
    if DRY:
        print(f'PATH first: {BIN} (agentbox -> {AGENTBOX}{"" if AGENTBOX.exists() else ", MISSING"})')
        missing = [lv for lv in LEVELS if lv not in L.TASKS]
        if missing:
            sys.exit(f'app-ladder has no level {missing}')
        return steps()
    put_agentbox_first()
    stop = None
    if MODEL.split('/')[0] in ('mlxvlm', 'mlxlm'):   # an MLX model: its server runs for the whole script
        sys.path.insert(0, str(ROOT / 'benches'))
        import local_engines
        stop = local_engines.serve(MODEL)
    try:
        steps()
    finally:
        if stop:
            stop()


if __name__ == '__main__':
    main()
