"""app-ladder: whole apps in increasing order of difficulty, to see where a model stops on long tasks (2026-12-07, owner: "coding
projects in increasing order of difficulty, from the todo list to the weather app to the cli tool to the e-commerce website,
so that we know exactly where the model stops working on long term tasks, how we could improve the harness ... only most
promising models go through the extended benching").

Each level is a folder levels/<NN-name>/:
  level.json   {"title", "kind": "web"|"cli"|"legacy", "minutes": time limit, "milestones": {"m1": "...", ...}, "env": {...}}
  spec.md      the instruction the model gets (the product spec and the contract the tests rely on)
  files/       the starting files copied into the workspace (seed data, a fake API, an existing codebase for legacy)
  hidden/      test_*.py: the hidden tests (unittest, `from ladder_test import *`), named test_m<N>_...: the milestone
  reference/   a reference solution: only for validating the hidden tests (`tasks.py check`), never shown to the model

Grading: hidden tests passed (partial credit), and per milestone (results/app_ladder.py). The model may use any stack: the
runtime offers the house stack (Python 3.12 + FastAPI, uvicorn, Jinja2, python-multipart, toolz; htmx 4, Basecoat,
Chart.js as files), no package downloads (the sandbox has no network).

    .venv/bin/python benches/app-ladder/tasks.py check [LEVEL]   reference = full marks, empty workspace = 0

LADDER_STACK=python|go|laravel-go (stacks.py) makes the run build with one stack (the A/B/C comparison); unset: any stack.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stacks   # noqa: E402

HERE = Path(__file__).resolve().parent
LEVELS = HERE / 'levels'
SANDBOX = HERE / 'sandbox.sb'
LADDER = Path.home() / '.local/share/agentbench-ladder'
RUNTIME = LADDER / 'runtime'
GRADER_PY = os.environ.get('LADDER_GRADER_PY', str(Path.home() / 'Code/test-core/.venv/bin/python'))
PORTS = list(range(18080, 18100))   # the app ports a model may use while it works (the sandbox opens them)
# the runtime first on PATH inside the sandbox: `python3` has FastAPI and friends
ENV = {'PATH': f"{RUNTIME / 'bin'}:/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:{Path.home() / '.local/bin'}",
       'LADDER_VENDOR': str(LADDER / 'vendor')}
STACK = stacks.current()
if STACK:
    ENV = dict(ENV, PATH=':'.join(STACK['path'] + [ENV['PATH']]), **STACK['env'])

RUNTIME_NOTE = f"""

## What you have

- `python3` (3.12) with FastAPI, uvicorn, Jinja2, python-multipart, httpx and toolz installed; Node.js without npm packages.
- Front-end libraries as files (copy what you use into the project): {LADDER / 'vendor'} (htmx 4.0.0, Basecoat 1.0.2, Chart.js 4.5.1).
- No network: nothing can be downloaded. Ports 18080-18099 on 127.0.0.1 are free for running the app while you work.
- Your own tests are welcome; hidden tests grade the result against the contract above.
"""


def _levels():
    out = {}
    for d in sorted(LEVELS.glob('[0-9][0-9]-*')):
        if not (d / 'level.json').exists() or not (d / 'spec.md').exists():
            continue   # a level being written: not ready yet
        meta = json.loads((d / 'level.json').read_text())
        out[d.name] = dict(meta, dir=d, area=meta.get('title', d.name), timeout=int(meta.get('minutes', 120)) * 60,
                           instruction=(d / 'spec.md').read_text() + RUNTIME_NOTE + (STACK['note'] if STACK else ''))
    return out


TASKS = _levels()


def write_files(task, dest):
    stacks.copy_skeleton(STACK, dest)   # the stack's starter first, the level's files over it
    src = task['dir'] / 'files'
    if src.exists():
        shutil.copytree(src, dest, dirs_exist_ok=True)


def run_hidden(task, workspace, timeout=1800):
    """The hidden tests against a copy of the workspace. Returns (passed, total, output)."""
    with tempfile.TemporaryDirectory() as t:
        app = Path(t) / 'app'
        shutil.copytree(workspace, app, ignore=shutil.ignore_patterns('__pycache__', '.pi*', 'node_modules', '.agentbox'))
        tests = Path(t) / 'tests'
        shutil.copytree(task['dir'] / 'hidden', tests)
        shutil.copy(HERE / 'ladder_test.py', tests / 'ladder_test.py')
        env = dict(os.environ, APP_DIR=str(app), LADDER_RUNTIME=str(RUNTIME), PYTHONDONTWRITEBYTECODE='1', **{k: str(v) for k, v in task.get('env', {}).items()})
        if STACK:   # the app runs with the stack's tools (ladder_test.app_env) and gets longer to start (a Go build)
            env.update(LADDER_APP_PATH=':'.join(STACK['path']), LADDER_APP_ENV=json.dumps(stacks.resolved_env(STACK, t)),
                       LADDER_START_TIMEOUT=str(STACK['start_timeout']))
        try:
            r = subprocess.run([GRADER_PY, '-m', 'unittest', 'discover', '-s', str(tests), '-p', 'test_*.py', '-v'], cwd=tests, env=env,
                               capture_output=True, text=True, timeout=timeout)
            out = r.stdout + r.stderr
        except subprocess.TimeoutExpired:
            return 0, None, f'timeout after {timeout}s'
        ran = int(m[1]) if (m := re.search(r'Ran (\d+) test', out)) else 0
        bad = sum(int(x) for x in re.findall(r'(?:failures|errors|skipped)=(\d+)', out))
        passed = max(0, ran - bad) if ran else 0
        # a class skipped in setUpClass (no start.sh) runs 0 tests: count them from the files, so a model that never
        # delivered the entry point shows 0/N, not 0/0
        planned = sum(len(re.findall(r'^\s+def (test_\w+)\(', f.read_text(), flags=re.M)) for f in tests.glob('test_*.py'))
        total = max(ran, planned)
        if total > ran:
            out += f'\n[app-ladder] {total - ran} planned tests did not run (counted as failed)\n'
        return passed, total, out


def run_visible(workspace, timeout=600):
    """The model's own tests, if it wrote some (not scored): pytest, unittest or npm test."""
    ws = Path(workspace)
    py = str(RUNTIME / 'bin/python')
    for cmd, marker in (([py, '-m', 'pytest', '-q'], 'tests'), ([py, '-m', 'unittest', 'discover', '-v'], None)):
        if marker and not (ws / marker).exists():
            continue
        try:
            r = subprocess.run(cmd, cwd=ws, capture_output=True, text=True, timeout=timeout, env=dict(os.environ, PATH=ENV['PATH']))
            return r.returncode == 0, r.stdout + r.stderr
        except Exception as e:
            return False, str(e)
    return True, 'no tests of its own'


def milestones(task, hidden_output):
    """{m1: (passed, total), ...} from the unittest -v lines (test_m1_... ok / FAIL / ERROR / skipped)."""
    out = {m: [0, 0] for m in task.get('milestones', {})}
    # a test with a docstring prints it on the next line, before "... ok"
    for m, status in re.findall(r'^test_(m\d+)_\w+ \([^)]*\)(?:\n[^\n]*?)?[^\n]*?\.\.\. (ok|FAIL|ERROR|skipped)', hidden_output, flags=re.M):
        c = out.setdefault(m, [0, 0])
        c[1] += 1
        c[0] += status == 'ok'
    return {m: tuple(v) for m, v in out.items()}


def check(only=None):
    """Validate each level: the reference gets every hidden test, an empty workspace gets none."""
    ok = True
    for name, task in TASKS.items():
        if only and only not in name:
            continue
        with tempfile.TemporaryDirectory() as t:
            ws = Path(t) / 'ws'
            ws.mkdir()
            write_files(task, ws)
            empty = run_hidden(task, ws)
            ref = task['dir'] / 'reference'
            if ref.exists():
                shutil.copytree(ref, ws, dirs_exist_ok=True)
            full = run_hidden(task, ws)
        good = full[1] and full[0] == full[1] and empty[0] == 0
        ok &= bool(good)
        print(f"{name}: reference {full[0]}/{full[1]}, starting files {empty[0]}/{empty[1]}  {'OK' if good else 'PROBLEM'}  "
              f"milestones {milestones(task, full[2])}")
        if not good:
            print(full[2][-3000:])
    return ok


if __name__ == '__main__':
    if sys.argv[1:2] == ['check']:
        sys.exit(0 if check(sys.argv[2] if len(sys.argv) > 2 else None) else 1)
    for n, t in TASKS.items():
        print(n, t['title'], f"{t.get('minutes')} min", list(t.get('milestones', {})))
