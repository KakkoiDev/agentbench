#!/usr/bin/env python3
"""The fast harness loop (asked for on 2026-12-04: "is there a way to experiment faster? make the whole process hours
instead of days?" ... "do all this"). The strategy is written up in docs/fast-harness-loop.md.

    fast_loop.py screen                       every model that passed its smoke (results/smoke-setup.json), a fixed sample
    fast_loop.py round r1 --models a,b        the harness round on the contenders: dev tasks that failed last round + one
                                              passing task per bench (regression), the held-out tasks never
    fast_loop.py heldout r3 --models a,b      the held-out tasks only (to check a round's gains are real)
    fast_loop.py report                       pass rates per phase and model

Speed: agentic tasks run 3 at a time against one loaded model (mlx-vlm batches them; Ollama, set to one request at a
time, still overlaps one task's tests with another's model time); mini's benches with --concurrency 3; each agentic task
capped at about twice its usual passing time (CAPS), so a task lost in thought counts as a failure instead of taking
an hour. The full benches without caps (results/resume_benches.py --round=final) confirm the result at the end.

mini: paused only while a phase step runs, resumed between steps (resume_benches.yield_to_mini). Results go to run
names with the phase in them (…-fast-screen, …-fast-r1), so every round keeps its own.
    cd ~/Code/colibri-poc && nohup .venv/bin/python results/fast_loop.py screen >> results/fast-loop.out 2>&1 &
"""
import concurrent.futures, json, os, re, signal, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resume_benches as R   # noqa: E402  (smoke results, yield_to_mini, models)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bench_env   # noqa: E402
import local_engines   # noqa: E402

BQ, F, RQ, ROOT, PY = R.BQ, R.F, R.RQ, R.ROOT, R.PY
os.environ['MLX_VLM_MAX_NUM_SEQS'] = '3'   # mlx-vlm: at most 3 conversations decoded at once (bounds memory)
os.environ['BENCH_MINI_SKILLS'] = F.MINIMATON_SKILLS
PARALLEL = 3
BENCHES = {   # task order as in each bench's tasks.py; the last one is held out (never tuned on)
    'agentic-v1': ['bugfix-inventory', 'feature-todo', 'refactor-dates', 'perf-top-words', 'bank-transfer'],
    'agentic-v2': ['parse-config', 'thread-safe-metrics', 'refactor-money', 'api-client', 'perf-sessions'],
    'agentic-v3': ['order-state-machine', 'kv-cli', 'ttl-cache', 'build-order', 'daily-totals'],
    'agentic-v4': ['calc-evaluator', 'ics-recurrence', 'money-multicurrency', 'json-patch', 'busy-intervals'],
}
HELDOUT = {b: t[-1] for b, t in BENCHES.items()}
DEV = {b: t[:-1] for b, t in BENCHES.items()}
SCREEN = {b: [t[0], t[2]] for b, t in DEV.items()}   # the same 8 tasks for every model
# seconds per task: about twice the 90th percentile of passing Inkling runs (updated from the analysis of past runs)
def conc(model):
    """mini's benches send up to 3 requests at once, but never more than Ollama serves at once (2026-12-08: Ollama's
    parallel requests now follow memory, see Minimaton's ops/ollama-fit.py; 3 requests queued behind one slot each
    waited out the others' time and hit mini's limit)."""
    if model.startswith(('mlx', 'mlxvlm/', 'llamacpp/')):
        return '3'
    try:
        pid = subprocess.run(['lsof', '-nP', '-iTCP:11434', '-sTCP:LISTEN', '-t'], capture_output=True, text=True).stdout.split()[0]
        env = subprocess.run(['ps', 'eww', '-o', 'command=', '-p', pid], capture_output=True, text=True).stdout
        slots = int(re.search(r'OLLAMA_NUM_PARALLEL=(\d+)', env)[1]) if 'OLLAMA_NUM_PARALLEL=' in env else 1
    except (IndexError, ValueError, TypeError):
        slots = 1
    return str(max(1, min(3, slots)))


DRY = '--dry-run' in sys.argv   # the mini parts with a fake model only (bench_queue runs this before queueing a round)
FAILED = []   # steps with a command that did not exit 0 (main exits 1 when there are any)
CAPS = {'agentic-v1': 900, 'agentic-v2': 1200, 'agentic-v3': 1800, 'agentic-v4': 1800}
GENERAL_LIMIT = 5   # items per general-v1 suite (20 in all)


def log(*a):
    print(time.strftime('%F %T'), *a, flush=True)


def run_dir(bench, model, phase):
    return ROOT / 'results' / f'{bench}-{RQ.slug(model)}-fast-{phase}'


def agentic_cmd(bench, model, phase, task):
    return [PY, 'agent_bench.py', 'run', '--bench', bench, '--name', f'{RQ.slug(model)}-fast-{phase}', '--model', BQ.pi_model(model),
            '--thinking', 'high', '--mode', 'best', '--timeout', str(CAPS[bench]), '--harness', 'agentbox', '--only', task, '--no-lock']


def solved(bench, model, phase):
    """{task: True/False} for a phase's results."""
    out = {}
    for p in run_dir(bench, model, phase).glob('*/result.json'):
        try:
            out[p.parent.name] = bool(json.loads(p.read_text()).get('solved'))
        except ValueError:
            pass
    return out


def previous(model, phase):
    """The latest phase before this one that has agentic results for the model."""
    order = ['screen'] + [f'r{i}' for i in range(1, 50)]
    before = order[:order.index(phase)] if phase in order else order
    for p in reversed(before):
        if any(run_dir(b, model, p).exists() for b in BENCHES):
            return p
    return None


def pick_tasks(model, phase, kind):
    if kind == 'screen':
        return SCREEN
    if kind == 'heldout':
        return {b: [t] for b, t in HELDOUT.items()}
    prev = previous(model, phase)
    if not prev or prev == 'screen':
        return DEV   # the first round: every dev task
    n = int(phase[1:])
    out = {}
    for b, tasks in DEV.items():
        res = solved(b, model, prev)
        fails = [t for t in tasks if res.get(t) is not True]
        passing = [t for t in tasks if res.get(t) is True]
        out[b] = fails + ([passing[n % len(passing)]] if passing else [])   # one passing task, a different one each round
    return out


def run_parallel(cmds, label, k=PARALLEL):
    logs = ROOT / 'results' / 'bench-logs'
    logs.mkdir(exist_ok=True)

    def one(i_cmd):
        i, cmd = i_cmd
        with open(logs / f'fast-{label}-{i:02d}.log', 'w') as out:
            return subprocess.run(cmd, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT).returncode
    with concurrent.futures.ThreadPoolExecutor(k) as ex:
        return list(ex.map(one, enumerate(cmds)))


def step(model, label, fn):
    """One GPU step: mini yields first, then is paused; the model's server runs for the step."""
    R.yield_to_mini()
    subprocess.run([PY, 'results/quiet_run.py', model, '--', 'true'], cwd=ROOT)   # wait for a quiet Mac
    stop = None
    RQ.pause(True)
    try:
        if RQ.engine_of(model):
            stop = local_engines.serve(model)
        t0 = time.time()
        try:   # 2026-12-08: the setup is checked and recorded before every step (a model half on the CPU is not measured)
            env = bench_env.require(model)
        except (bench_env.SetupError, OSError) as e:
            log('SETUP PROBLEM, step skipped:', model, label, e)
            FAILED.append(f'{model} {label}: setup: {e}')
            return
        d = ROOT / 'results' / 'bench-env'
        d.mkdir(exist_ok=True)
        (d / f"{RQ.slug(model)}-{RQ.slug(label)}-{time.strftime('%Y%m%d-%H%M')}.json").write_text(json.dumps(env, indent=1))
        log('start', model, label)
        rc = fn()
        log('end', model, label, f'{(time.time() - t0) / 60:.1f} min', 'rc', rc)
        bad = [x for x in (rc if isinstance(rc, list) else [rc]) if x not in (0, None)]
        if bad:   # 2026-12-08: a crashed or invalid part (exit 3: harness error) fails the round, not only its log line
            FAILED.append(f'{model} {label}: rc {rc}')
    finally:
        if stop:
            stop()
        RQ.pause(False)


def model_phase(model, phase, kind):
    tasks = pick_tasks(model, phase, kind)
    cmds = [agentic_cmd(b, model, phase, t) for b, ts in tasks.items() for t in ts
            if not (run_dir(b, model, phase) / t / 'result.json').exists()]
    slug = RQ.slug(model)
    if cmds and not DRY:
        step(model, f'agentic {phase} ({len(cmds)} tasks)', lambda: run_parallel(cmds, f'{slug}-{phase}'))
    if kind == 'heldout':
        return
    t = f'{slug}-fast-{phase}'
    mini = [
        ('family standard', [PY, 'dropbox_bench.py', 'family', '--mini-py', BQ.V33, '--model', BQ.pi_model(model), '--concurrency', conc(model), '--tag', f'{t}-standard']),
        ('family hard', [PY, 'dropbox_bench.py', 'family', '--suite', 'hard', '--mini-py', BQ.V33, '--model', BQ.pi_model(model), '--concurrency', conc(model), '--tag', f'{t}-hard']),
        ('calendar', [PY, 'dropbox_bench.py', 'calendar', '--model', BQ.pi_model(model), '--tag', t]),
        ('mini lang', [PY, 'dropbox_bench.py', 'mini', '--mini-py', BQ.V33, '--model', BQ.pi_model(model), '--cases', 'lang', '--concurrency', conc(model), '--tag', f'lang-{t}']),
        ('mini en', [PY, 'dropbox_bench.py', 'mini', '--mini-py', BQ.V33, '--model', BQ.pi_model(model), '--cases', 'en', '--concurrency', conc(model), '--tag', f'en-{t}']),
        ('general', [PY, 'general_bench.py', 'run', '--model', BQ.pi_model(model), '--name', f'fast-{phase}', '--limit', str(GENERAL_LIMIT)]),
    ]
    if kind == 'screen':   # screening: the two family suites and general; mini and calendar wait for the rounds
        mini = [x for x in mini if x[0] in ('family standard', 'family hard', 'general')]
    marks = ROOT / 'results' / 'best-markers'
    if DRY:   # 2026-12-08: every mini part through its whole harness with a fake model, no GPU, nothing marked done
        bad = []
        for d, c in mini:
            if 'dropbox_bench.py' not in c:
                continue   # agentic and general have no dry run yet
            r = subprocess.run(c + ['--dry-run'], cwd=ROOT, capture_output=True, text=True)
            log('dry run', d, 'rc', r.returncode, (r.stdout.strip().splitlines() or [''])[-1][:160])
            if r.returncode:
                bad.append(f'{d}: rc {r.returncode}: ' + ' | '.join((r.stdout + r.stderr).strip().splitlines()[-3:])[:400])
        FAILED.extend(f'{model} dry run {b}' for b in bad)
        return
    todo = [(d, c) for d, c in mini if not (marks / f'{t}-{RQ.slug(d)}' / 'DONE').exists()]
    if not todo:
        return

    def run_all():
        rcs = []
        for d, c in todo:
            with open(ROOT / 'results' / 'bench-logs' / f'fast-{t}-{RQ.slug(d)}.log', 'w') as out:
                rc = subprocess.run(c, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT).returncode
            if rc == 0:
                (marks / f'{t}-{RQ.slug(d)}').mkdir(parents=True, exist_ok=True)
                (marks / f'{t}-{RQ.slug(d)}' / 'DONE').touch()
            rcs.append(rc)
        return rcs
    step(model, f'assistant + general {phase}', run_all)


def report_models():
    """Every model with fast-loop results (2026-12-08: the report listed only R.CORE, so Flint never showed)."""
    slugs = {}
    for p in (ROOT / 'results').glob('agentic-v*-*-fast-*'):
        m = re.match(r'agentic-v\d+-(.+)-fast-(screen|r\d+)$', p.name)
        if m:
            slugs[m[1]] = None
    known = {RQ.slug(m): m for m in list(R.CORE) + list(R.smoke_ok())}
    return [known.get(s, s) for s in sorted(slugs, key=lambda s: (s not in known, s))]


def report():
    for model in report_models():
        for phase in ['screen'] + [f'r{i}' for i in range(1, 20)]:
            rows = {b: solved(b, model, phase) for b in BENCHES}
            n = sum(len(v) for v in rows.values())
            if n:
                ok = sum(sum(v.values()) for v in rows.values())
                print(f'{model:40s} {phase:7s} agentic {ok}/{n}  ' + '  '.join(f'{b[-2:]} {sum(v.values())}/{len(v)}' for b, v in rows.items() if v))


def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        sys.exit(__doc__)
    if a[0] == 'report':
        return report()
    kind = a[0]
    phase = 'screen' if kind == 'screen' else a[1]
    only = next((x.split('=', 1)[1] for x in a if x.startswith('--models=')), None)
    if '--models' in a:
        only = a[a.index('--models') + 1]
    ok = R.smoke_ok()
    models = [m for m in (only.split(',') if only else R.CORE) if m in ok]
    log(kind, phase, 'models:', models, '(not ready: ' + ', '.join(m for m in R.CORE if m not in ok) + ')')
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    t0 = time.time()
    if DRY:
        for m in models:
            model_phase(m, phase, 'round' if kind == 'round' else kind)
        log('DRY RUN', 'failed: ' + '; '.join(FAILED) if FAILED else 'ok')
        sys.exit(1 if FAILED else 0)
    try:
        for m in models:
            model_phase(m, phase, 'round' if kind == 'round' else kind)
    finally:
        RQ.stop_models()
        RQ.pause(False)
    log(f'FAST_{kind.upper()}_{phase}_DONE in {(time.time() - t0) / 3600:.1f} h')
    report()
    if FAILED:
        log('FAILED STEPS (their results are not counted as done; rerun the same command):', *FAILED)
        sys.exit(1)


if __name__ == '__main__':
    main()
