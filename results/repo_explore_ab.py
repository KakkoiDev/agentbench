#!/usr/bin/env python3
"""repo-explore with and without the code graph, on the MLX 3-bit Inkling (2026-12-06, owner: "repo exploration benches,
with and without the repo graph. Use Reactjs as example and big open source e-commerce repo").

Arm A: --harness agentbox (read, grep, find, bash...). Arm B: --harness agentbox-graph (the same plus code_explain,
code_query, code_path from graphify; the graph is built inside the timed run). Same model, thinking high, best mode.
Smoke first (one easy task per arm, 15 min); if either arm cannot produce answer.json, the full runs do not start.

    queue: results/bench_queue.py add script results/repo_explore_ab.py [MODEL]
"""
import json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = str(ROOT / '.venv/bin/python')
MODEL = sys.argv[1] if len(sys.argv) > 1 else 'mlxvlm/inkling-2-mini-mlx-3bit'
SLUG = MODEL.replace(':', '-').replace('/', '-')
ARMS = {'nograph': 'agentbox', 'graph': 'agentbox-graph'}
# agentbox's development copy (branch auto-harness), which has the repo-graph part (the installed one did not: KeyError 'tools')
os.environ['PATH'] = f"{ROOT / 'results/auto-harness/bin'}:{os.environ['PATH']}"


def run(name, harness, extra):
    cmd = [PY, 'results/quiet_run.py', MODEL, '--', PY, 'agent_bench.py', 'run', '--bench', 'repo-explore', '--name', name,
           '--model', MODEL if MODEL.split('/')[0] in ('mlxvlm', 'mlxlm') else f'ollama/{MODEL}', '--thinking', 'high',
           '--mode', 'best', '--harness', harness, *extra]
    print(' '.join(cmd), flush=True)
    return subprocess.run(cmd, cwd=ROOT).returncode


def steps():
    for arm, harness in ARMS.items():
        name = f'{SLUG}-{arm}-smoke'
        run(name, harness, ['--only', 'react-a1', '--timeout', '900'])
        res = ROOT / 'results' / f'repo-explore-{name}' / 'react-a1' / 'result.json'
        r = json.loads(res.read_text()) if res.exists() else {}
        if r.get('hidden_total') is None:
            sys.exit(f'repo-explore smoke failed for {arm}: {res} ({r}); full runs not started')
        print(f'smoke {arm}: {r.get("hidden_passed")}/{r.get("hidden_total")}', flush=True)
    for arm, harness in ARMS.items():
        run(f'{SLUG}-{arm}-r1', harness, ['--timeout', '2400'])


def main():
    stop = None
    if MODEL.split('/')[0] in ('mlxvlm', 'mlxlm'):   # the MLX server runs for the whole script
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
