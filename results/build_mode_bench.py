#!/usr/bin/env python3
"""agentbox build mode on agentic-v5 and agentic-v6 (2026-12-06: "make the harness TDD... planning a separate step...
judges at every step"; measured against the same model on the plain agentbox harness: nvfp4 7/15 on v5, 0-1/8 on v6).

Smoke first (the owner's rule since 2026-12-06): one agentic-v1 task with a 20-minute cap must run through the build
loop (a plan written, a judge's verdict, no harness error) before the long runs start; if it does not, nothing else runs.
Runs through the bench queue: agentbench's `pipeline.py script results/build_mode_bench.py [MODEL]`.
"""
import json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = str(ROOT / '.venv/bin/python')
MODEL = sys.argv[1] if len(sys.argv) > 1 else 'mlxvlm/inkling-2-mini-mlx-3bit'   # 2026-12-06: the 3-bit MLX build only (owner)
SLUG = MODEL.replace(':', '-').replace('/', '-')
# agentbox's development copy (branch auto-harness), where `build` lives
os.environ['PATH'] = f"{ROOT / 'results/auto-harness/bin'}:{os.environ['PATH']}"


def run(bench, name, extra):
    cmd = [PY, 'results/quiet_run.py', MODEL, '--', PY, 'agent_bench.py', 'run', '--bench', bench, '--name', name,
           '--model', MODEL if MODEL.split('/')[0] in ('mlxvlm', 'mlxlm') else f'ollama/{MODEL}', '--thinking', 'high', '--mode', 'best', '--harness', 'agentbox-build', *extra]
    print(' '.join(cmd), flush=True)
    return subprocess.run(cmd, cwd=ROOT).returncode


def main():
    stop = None
    if MODEL.split('/')[0] in ('mlxvlm', 'mlxlm'):   # an MLX model: its server runs for the whole script (Ollama loads by itself)
        sys.path.insert(0, str(ROOT / 'benches'))
        import local_engines
        stop = local_engines.serve(MODEL)
    try:
        steps()
    finally:
        if stop:
            stop()


def steps():
    smoke = f'{SLUG}-build-smoke'
    rc = run('agentic-v1', smoke, ['--only', 'bugfix-inventory', '--timeout', '1200'])
    out = ROOT / 'results' / f'agentic-v1-{smoke}' / 'bugfix-inventory'
    events = (out / 'pi.jsonl').read_text(errors='replace') if (out / 'pi.jsonl').exists() else ''
    summary = next((json.loads(l) for l in reversed(events.splitlines()) if '"agentbox_build"' in l), None)
    if rc != 0 or not summary or not summary.get('judges'):
        sys.exit(f'build-mode smoke failed (rc {rc}, summary {summary and summary.get("phase")}): see {out}; long runs not started')
    print('smoke ok:', summary['phase'], [t['state'] for t in summary['todos']], flush=True)
    for bench in ('agentic-v5', 'agentic-v6'):
        run(bench, f'{SLUG}-build-r1', ['--timeout', '14400'])


if __name__ == '__main__':
    main()
