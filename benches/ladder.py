#!/usr/bin/env python3
"""The agent ladder: short agent tasks, one rung at a time, to find harness issues and model quirks in minutes
(2026-12-10, owner: "the loops are too long, we need to have faster iterations. make 1 minute tests ... when 1 min is ok,
make 2 min test, all the way to 5 min tasks"; then "i want to have this kind of model hardening for every new models to
detect harness issues and model quirks quickly. add this to the smoke and hardening protocol").

    .venv/bin/python benches/ladder.py MODEL [--limit=SECONDS (per task; default the rung's minutes)] [--runs=2] [--need=4] [--from=1] [--to=5] [--thinking=high]
                                             [--agentbox=PATH] [--tag=NAME] [--dry-run]
    .venv/bin/python benches/ladder.py --report RUN_DIR [RUN_DIR...]   # read runs already made, no model call
    queue: .venv/bin/python results/bench_queue.py add script "benches/ladder.py MODEL"

Rung N is benches/ladder-Nm (five tasks, each stopped after N minutes; a run of a rung takes ~N x 3 minutes). Each rung
runs --runs times (one run says little: LFM's agentic v1-v4 score moved 0 -> 3 -> 0 between runs of the same harness).
A rung is passed when every run solves at least --need of its 5 tasks; the climb stops at the first rung not passed,
and the rungs above it are not run. Then fix what the report shows (docs/26-recipes.md recipe 5.0) and climb again.

After each run the transcripts are read and every task gets its signals, in two boxes:
  harness  what the harness can fix: tool errors (paths, made-up tool names, bad arguments, a test run that hung, the
           sandbox, engine errors), a task that timed out with the model still working
  model    quirks to work around or to record: calls written as text or JSON, calls left in the thinking, endings without
           a passing test run, long thinking turns, edits that change nothing, notes it ignored
Results: results/ladder-Nm-<model>-<tag>-<run>/ (as any agent bench) and results/ladder/<model>.json (rungs, scores,
signal counts with an example each).
"""
import importlib.util, json, re, subprocess, sys, time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = str(ROOT / '.venv/bin/python')
OUT = ROOT / 'results/ladder'
TASKS_PER_RUNG = 5

# keep-going's notes (extensions/pi-core/keep-going in agentbox): the start of each, and what it says about the model
NOTES = {
    'Your last reply was a tool call or a plan written as text': ('model', 'note: call or plan written as text'),
    'You changed files and have not run the tests': ('model', 'note: finished with changes no passing test run checked'),
    'Your last turn thought for a long time': ('model', 'note: thought too long without acting'),
    'Your last turn ran out of output space': ('model', 'note: turn hit the output limit'),
    'Your last tool call was cut off or malformed': ('model', 'note: broken tool call (engine rejected it)'),
}
# tool results that are errors: (pattern, box, label)
TOOL_ERRORS = [
    (r'nothing changed: the new text is the same', 'model', 'edit that changes nothing'),
    (r'syntax error now in this file', 'model', 'edit left a syntax error'),
    (r'did not finish in \d+ s', 'harness', 'test run hung or too slow (stopped)'),
    (r'Tool .* not found|tool not found|Unknown tool', 'harness', 'made-up tool name'),
    (r'Validation failed for tool|invalid tool call arguments|must have required property', 'harness', 'bad tool arguments'),
    (r'outside the task folder|does not exist|No such file or directory', 'harness', 'wrong path'),
    (r'Operation not permitted|\[stay-inside\] Blocked', 'harness', 'blocked by the sandbox'),
    (r'lines \d+-\d+ do not exist', 'model', 'line numbers out of range'),
]
LONG_THINKING = 8000   # characters in one turn's thinking (LFM: ~20 s of a 2-minute task)


def events(run_task):
    for line in (run_task / 'pi.jsonl').open(errors='replace'):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get('type') == 'message_end' and isinstance(e.get('message'), dict):
            yield e['message']


def text_of(m):
    c = m.get('content')
    if isinstance(c, str):
        return c
    return '\n'.join(x.get('text', '') for x in c or [] if isinstance(x, dict) and x.get('type') == 'text')


def at_the_end(run_task):
    """What the run was doing when it was stopped: ('tool', name), ('text', reply so far), ('thinking', characters) or
    ('', '')."""
    doing, text, think, tool = '', '', 0, ''
    for line in (run_task / 'pi.jsonl').open(errors='replace'):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        ty = e.get('type')
        if ty == 'message_start':
            doing, text, think = '', '', 0
        elif ty == 'message_update':
            a = e.get('assistantMessageEvent') or {}
            if a.get('type') == 'text_delta':
                doing, text = 'text', (text + a.get('delta', ''))[:4000]
            elif a.get('type') == 'thinking_delta':
                doing, think = 'thinking', think + len(a.get('delta', ''))
        elif ty == 'message_end':
            doing = ''
        elif ty == 'tool_execution_start':
            doing, tool = 'tool', e.get('toolName', '')
        elif ty == 'tool_execution_end':
            doing = ''
    return doing, {'tool': tool, 'text': text, 'thinking': f'{think} characters of thinking in the last turn'}.get(doing, '')


def diagnose(run_task):
    """Signals of one task run: Counter of (box, label) and an example for each."""
    sig, ex = Counter(), {}
    def add(box, label, example=''):
        sig[(box, label)] += 1
        ex.setdefault((box, label), example[:200])
    try:
        r = json.loads((run_task / 'result.json').read_text())
    except (OSError, ValueError):
        add('harness', 'no result (the run failed to start or crashed)')
        return sig, ex, {}
    last_text, tested_ok = '', None
    for m in events(run_task):
        role = m.get('role')
        if role == 'assistant':
            parts = m.get('content') or []
            think = sum(len(p.get('thinking', '')) for p in parts if isinstance(p, dict) and p.get('type') == 'thinking')
            if think > LONG_THINKING:
                add('model', f'long thinking turn (>{LONG_THINKING} characters)', f'{think} characters')
            for p in parts:
                if isinstance(p, dict) and p.get('type') == 'toolCall':
                    pid = str(p.get('id', ''))
                    if pid.startswith('kg_'):
                        add('model', 'call left in the thinking (repaired)', p.get('name', ''))
                    elif pid.startswith('kj_'):
                        add('model', 'call written as JSON text (repaired)', p.get('name', ''))
            if m.get('stopReason') == 'error':
                add('harness', 'engine error', str(m.get('errorMessage', '')))
            t = text_of(m).strip()
            if t:
                last_text = t
        elif role == 'toolResult':
            t = text_of(m)
            if m.get('toolName') == 'run_tests' or re.search(r'\bRan \d+ tests?\b', t):
                tested_ok = not m.get('isError')
            if "cd'd to" in t and 'outside the task folder' in t:
                add('model', 'cd outside the task folder', t[-160:])
            own = m.get('toolName') in ('bash', 'run_tests')   # their output is the model's code failing (a test, an import)
            moved_out = "cd'd to" in t and 'outside the task folder' in t   # the sandbox was right: the model left the folder
            if m.get('isError') and not moved_out and (not own or re.search(r'Operation not permitted|\[stay-inside\]|did not finish in \d+ s', t)):
                # only the harness's tools, the sandbox and a hung test run say something about the harness
                for pat, box, label in TOOL_ERRORS:
                    if own and box == 'harness' and label not in ('blocked by the sandbox', 'test run hung or too slow (stopped)'):
                        continue
                    if (hit := re.search(pat, t)):
                        line = t[t.rfind('\n', 0, hit.start()) + 1:].split('\n', 1)[0]
                        add(box, label, line.strip())
                        break
        elif role in ('user', 'custom'):
            t = text_of(m)
            for start, (box, label) in NOTES.items():
                if t.startswith(start):
                    add(box, label)
    if r.get('timed_out'):
        doing, text = at_the_end(run_task)
        if doing == 'tool':
            add('harness', 'timed out inside a tool call (a tool that hangs)', text)
        elif doing == 'text' and text.lstrip().startswith(('{', '```json')):
            add('model', 'timed out writing a JSON plan as its reply (runaway)', text[:120])
        elif doing == 'thinking':
            add('model', 'timed out while thinking', text)
        else:
            add('model', 'timed out (still working at the limit)')
    elif not r.get('solved'):
        if last_text.startswith('{') or last_text.startswith('```json'):
            add('model', 'ended on JSON instead of an answer', last_text[:120])
        if tested_ok is not True:
            add('model', 'ended without a passing test run', last_text[:120])
        elif r.get('visible_pass') and not r.get('solved'):
            add('model', 'visible tests pass, hidden fail (missed part of the spec)')
    return sig, ex, r


def report(run_dirs):
    """Score and signals of runs (results/ladder-Nm-... folders): printed, and returned as a dict."""
    total, examples, runs = Counter(), {}, []
    for d in map(Path, run_dirs):
        tasks = sorted(p for p in d.iterdir() if p.is_dir() and (p / 'pi.jsonl').exists())
        solved, rows = 0, []
        for t in tasks:
            sig, ex, r = diagnose(t)
            solved += bool(r.get('solved'))
            total.update(sig)
            for k, v in ex.items():
                examples.setdefault(k, f'{t.name}: {v}')
            rows.append(dict(task=t.name, solved=bool(r.get('solved')), wall_s=r.get('wall_s'),
                             signals={f'{b}: {l}': n for (b, l), n in sig.items()}))
        runs.append(dict(run=str(d.relative_to(ROOT) if d.is_absolute() and ROOT in d.parents else d), solved=solved,
                         tasks=len(tasks), rows=rows))
        print(f'{d.name}: {solved}/{len(tasks)}  ' + '  '.join(f"{x['task']}{'+' if x['solved'] else '-'}" for x in rows), flush=True)
    for box in ('harness', 'model'):
        items = sorted(((l, n) for (b, l), n in total.items() if b == box), key=lambda x: -x[1])
        if items:
            print(f'  {box}:')
            for l, n in items:
                print(f'    {n:4d}  {l}  e.g. {examples[(box, l)][:140]!r}')
    return dict(runs=runs, signals=[dict(box=b, signal=l, count=n, example=examples[(b, l)]) for (b, l), n in total.most_common()])


def slug(model):
    return model.replace('/', '-').replace(':', '-')


def rung_problem(bench):
    """Why benches/<bench>/tasks.py cannot run, or ''. agent_bench needs TASKS and the write_files, run_hidden and
    run_visible helpers (ladder-5m first shipped without them and the rung was recorded as failed)."""
    spec = importlib.util.spec_from_file_location(f'{bench}_check', ROOT / 'benches' / bench / 'tasks.py')
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as e:
        return f'{type(e).__name__}: {e}'
    missing = [n for n in ('TASKS', 'write_files', 'run_hidden', 'run_visible') if not hasattr(mod, n)]
    if missing:
        return 'missing ' + ', '.join(missing)
    if len(mod.TASKS) != TASKS_PER_RUNG:
        return f'{len(mod.TASKS)} tasks, want {TASKS_PER_RUNG}'
    return ''


def main():
    argv = sys.argv[1:]
    if argv[:1] == ['--report']:
        report(argv[1:])
        return 0
    opt = lambda k, d: next((a.split('=', 1)[1] for a in argv if a.startswith(f'--{k}=')), d)
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 1:
        sys.exit(__doc__)
    model = args[0]
    runs, need = int(opt('runs', 2)), int(opt('need', 4))
    lo, hi = int(opt('from', 1)), int(opt('to', 5))
    tag = opt('tag', time.strftime('%m%d-%H%M'))
    # --limit: no time pressure; best mode, where --timeout can raise a task's own limit (timed mode keeps the task's 60 s:
    # the first --limit=300 run, cards13, still stopped at 60 s)
    extra = ['--thinking', opt('thinking', 'high'), '--mode', 'best' if opt('limit', '') else 'timed', '--harness', 'agentbox']
    if opt('agentbox', ''):
        extra += ['--agentbox', opt('agentbox', '')]
    dry = '--dry-run' in argv
    summary = dict(model=model, tag=tag, need=f'{need}/{TASKS_PER_RUNG} in each of {runs} runs', rungs=[])
    prior = OUT / f'{slug(model)}.json'
    if lo > 1 and prior.exists():   # --from=N climbs on from the rungs already recorded below N
        summary['rungs'] = [r for r in json.loads(prior.read_text()).get('rungs', []) if r['minutes'] < lo]
    for n in range(lo, hi + 1):
        bench = f'ladder-{n}m'
        if not (ROOT / 'benches' / bench / 'tasks.py').exists():
            print(f'{bench}: no such rung yet (benches/{bench}/tasks.py), stopping', flush=True)
            summary['stopped'] = f'{bench} does not exist'
            break
        bad = rung_problem(bench)
        if bad:
            print(f'{bench}: broken task file, not run: {bad}', flush=True)
            summary['stopped'] = f'{bench} broken: {bad}'
            break
        dirs = []
        for k in range(1, runs + 1):
            name = f'{slug(model)}-{tag}-{k}'
            cmd = [PY, 'benches/engine_agent.py', model, bench, name, *extra, '--timeout', str(int(opt('limit', '0')) or n * 60)] + (['--dry-run'] if dry else [])
            print(f'ladder: {bench} run {k}/{runs}', flush=True)
            rc = subprocess.run(cmd, cwd=ROOT).returncode
            if dry:
                continue
            if rc:
                print(f'{bench} run {k} failed (exit {rc})', flush=True)
                summary['stopped'] = f'{bench} run {k}: exit {rc}'
                break
            dirs.append(ROOT / 'results' / f'{bench}-{name}')
        if dry:
            continue
        rung = dict(rung=bench, minutes=n, **report(dirs))
        rung['passed'] = len(rung['runs']) == runs and all(r['solved'] >= need for r in rung['runs'])
        summary['rungs'].append(rung)
        print(f'{bench}: {"passed" if rung["passed"] else "NOT passed"} '
              f'({", ".join(str(r["solved"]) for r in rung["runs"])} of {TASKS_PER_RUNG}; need {need})', flush=True)
        if not rung['passed']:
            summary['stopped'] = f'{bench} not passed'
            break
    if not dry:
        OUT.mkdir(parents=True, exist_ok=True)
        passed = {r['minutes'] for r in summary['rungs'] if r['passed']}
        top = 0
        while top + 1 in passed:   # the highest rung with every rung below it passed too
            top += 1
        summary['highest_passed_minutes'] = top
        (OUT / f'{slug(model)}.json').write_text(json.dumps(summary, indent=1))
        print(f'highest rung passed: {top} min -> results/ladder/{slug(model)}.json', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
