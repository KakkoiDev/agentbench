"""aider-polyglot: Aider's polyglot benchmark (github.com/Aider-AI/polyglot-benchmark), the languages this Mac can run.

Asked for on 2026-12-06 ("add aider's benches too") so the local models can be compared with published scores
(aider.chat/docs/leaderboards: the same 225 Exercism exercises, 6 languages). Python (34) and Go (38; go/counter has no tests to grade by) run here with no
install; C++ (cmake), Java (a JDK + gradle), Rust (cargo) and JavaScript (jest from npm) need toolchains that are not
installed, so those 152 tasks are left out until the owner OKs the installs (LANGS below).

Protocol, close to Aider's: the agent gets the exercise's instructions and its files, the full official tests included,
and may run them (Aider shows the test output once, after a first try; an agent runs them as often as it likes, so these
numbers sit between Aider's "pass@1" and "pass@2" and are not the same measure). Grading restores the official test
files (changing them does not help) and runs them: solved = every test passes. The reference fix is the exercise's
example solution. The source files are the copy at benches/agentic-v5/sources/polyglot-benchmark (commit 7e0611e,
2024-12-22; Exercism content, MIT: see agentic-v5/SOURCES.md); the sandbox keeps them, and agentic-v5's runs, unreadable.

    .venv/bin/python benches/aider-polyglot/tasks.py [--only py-forth,go-forth]     # validate the tasks
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / 'agentic-v5' / 'sources' / 'polyglot-benchmark'
SANDBOX = HERE / 'sandbox.sb'
LANGS = {'python': 'py', 'go': 'go'}   # cpp, java, javascript, rust: toolchains not installed (see the docstring)
# Go's caches go in the run's own temp folder: the sandbox closes the home folder (agent_bench fills {tmp} in)
ENV = {'GOCACHE': '{tmp}/go-build', 'GOPATH': '{tmp}/gopath', 'GOMODCACHE': '{tmp}/gopath/pkg/mod', 'GOTOOLCHAIN': 'local',
       'GOFLAGS': '-mod=mod', 'GOTELEMETRY': 'off'}
TEST_CMD = {'python': 'python3 -m unittest discover -p "*_test.py" -v', 'go': 'go test ./...'}
# Aider's own instruction wording (benchmark/benchmark.py), plus how to run the tests
ASK = ("\n\n####\n\nUse the above instructions to modify the supplied files: {files}\n"
       "Don't change the names of existing functions or classes, as they may be referenced from other code like unit tests, etc.\n"
       "Only use standard libraries, don't suggest installing any packages.\n"
       "The tests are in {tests}; run them with `{cmd}`. Do not change the test files: the official ones are used for grading.")


def _instructions(ex):
    docs = [ex / '.docs' / f for f in ('introduction.md', 'instructions.md', 'instructions.append.md')]
    return '\n\n'.join(p.read_text().strip() for p in docs if p.exists())


def _lang(workspace):
    return 'go' if Path(workspace, 'go.mod').exists() else 'python'


TASKS = {}
for _lang_name, _prefix in LANGS.items():
    for _ex in sorted((SRC / _lang_name / 'exercises' / 'practice').iterdir()):
        if (_ex / '.meta' / '.skip_tests').exists():
            continue   # go/counter: the exercise is writing tests for given implementations; it has no tests to grade by
        _cfg = json.loads((_ex / '.meta' / 'config.json').read_text())['files']
        # every file the exercise ships (some configs list fewer: go/bottle-song's cases_test.go, dnd-character's go.mod)
        _given = sorted(f.name for f in _ex.iterdir() if f.is_file() and not f.name.startswith('.'))
        _tests = {f: (_ex / f).read_text() for f in _given if re.search(r'_test\.(py|go)$', f)}
        _examples = _cfg['example']
        assert len(_examples) == len(_cfg['solution']) or len(_cfg['solution']) == 1, _ex
        TASKS[f'{_prefix}-{_ex.name}'] = dict(
            area=f'{_lang_name}: {_ex.name}',
            lang=_lang_name,
            source=f'Aider polyglot benchmark, {_lang_name}/exercises/practice/{_ex.name} (Exercism, MIT)',
            instruction=_instructions(_ex) + ASK.format(files=', '.join(_cfg['solution']), tests=', '.join(_cfg['test']),
                                                         cmd=TEST_CMD[_lang_name]),
            files={f: (_ex / f).read_text() for f in _given},
            hidden=_tests,
            fix={sol: (lambda ref: lambda _old: ref)((_ex / ex).read_text()) for sol, ex in zip(_cfg['solution'], _examples)},
        )


def write_files(task, dest):
    for rel, text in task['files'].items():
        p = Path(dest, rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


def _env(tmp):
    import os
    return dict(os.environ, **{k: v.replace('{tmp}', tmp) for k, v in ENV.items()})


def _run(workspace, lang, timeout):
    """Run the tests in a workspace: (passed, total, ok, output)."""
    with tempfile.TemporaryDirectory() as tmp:
        cmd = [sys.executable, '-I', '-m', 'unittest', 'discover', '-p', '*_test.py', '-v'] if lang == 'python' else ['go', 'test', '-v', './...']
        try:
            r = subprocess.run(cmd, cwd=workspace, capture_output=True, text=True, timeout=timeout, env=_env(tmp))
        except subprocess.TimeoutExpired:
            return 0, None, False, f'timeout after {timeout}s'
    out = r.stdout + r.stderr
    if lang == 'python':
        total = int(m[1]) if (m := re.search(r'Ran (\d+) test', out)) else 0
        failed = sum(int(x) for x in re.findall(r'(?:failures|errors)=(\d+)', out))
        passed = total - failed if total else 0
    else:   # every test and subtest result line; a build failure counts as one failed test
        passed, failed = len(re.findall(r'--- PASS', out)), len(re.findall(r'--- FAIL', out))
        total = passed + failed or 1
        if r.returncode != 0 and passed == total:
            passed = total - 1
    return passed, total, r.returncode == 0, out


def run_hidden(task, workspace, timeout=120):
    """The workspace with the official test files put back, tests run. Returns (passed, total, output)."""
    with tempfile.TemporaryDirectory() as d:
        shutil.copytree(workspace, d, dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__', '.pi*'))
        for rel, text in task['hidden'].items():
            Path(d, rel).write_text(text)
        passed, total, ok, out = _run(d, task['lang'], timeout)
        return (total if ok and total else min(passed, (total or 1) - 1) if total else 0), total, out


def run_visible(workspace, timeout=120):
    passed, total, ok, out = _run(workspace, _lang(workspace), timeout)
    return ok, out


def validate(only=()):
    bad = 0
    for name, task in TASKS.items():
        if only and name not in only:
            continue
        with tempfile.TemporaryDirectory() as start, tempfile.TemporaryDirectory() as fixed:
            write_files(task, start)
            passed, total, _ = run_hidden(task, start)
            write_files(task, fixed)
            for rel, change in task['fix'].items():
                p = Path(fixed, rel)
                p.write_text(change(p.read_text() if p.exists() else ''))
            fpassed, ftotal, out = run_hidden(task, fixed)
            vis_ok, vis_out = run_visible(fixed)
            refactor = 'refactor' in task['instruction'].lower()   # go/ledger, go/markdown: the tests pass from the start (Aider keeps them)
            ok = ftotal and fpassed == ftotal and (passed < (total or 1) or refactor) and vis_ok
            print(f"{'ok  ' if ok else 'FAIL'} {name}: start {passed}/{total}, reference fix {fpassed}/{ftotal}, visible with fix {'pass' if vis_ok else 'FAIL'}",
                  flush=True)
            if not ok:
                bad += 1
                print(out[-1500:], vis_out[-600:])
    print(f'{len(only or TASKS) - bad}/{len(only or TASKS)} tasks valid')
    return bad


if __name__ == '__main__':
    a = sys.argv[1:]
    sys.exit(1 if validate(set(a[a.index('--only') + 1].split(',')) if '--only' in a else ()) else 0)
