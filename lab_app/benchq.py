"""The bench queue for the lab app's Benches screen: results/resume_queue.py runs every bench for the
Ollama models, model by model, smallest first, and writes results/bench-progress.json. This reads it
and the running job's log for live progress, and starts or stops the queue.
"""
import json, os, re, signal, subprocess, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROGRESS = ROOT / 'results' / 'bench-progress.json'
# every queue that writes the same kind of progress file: the first queue (resume_queue.py), the best-result queue
# (best_queue.py), smoke tests and one-off queues built on best_queue (full_iq3.py, 2026-12-03). The screen shows the
# one running now, else the one updated last. Before 2026-12-03 it read bench-progress.json only, so the newer queues'
# runs never showed.
QUEUES = ('bench-progress.json', 'best-progress.json', 'smoke-progress.json', 'full-*-progress.json')
QUEUE = ROOT / 'results' / 'resume_queue.py'
PY = ROOT / '.venv' / 'bin' / 'python'
OUT = ROOT / 'results' / 'bench-queue.out'

# items each kind of job works through, and how its log shows one finished
TOTAL = {'family': 12, 'hard': 10, 'expert': 10, 'mini-en': 14, 'mini-lang': 8, 'coding': 5, 'speed': 10, 'concurrency': 1, 'arena-league': 1, 'arena-lab': 1, 'arena-import': 1}
CASE = re.compile(r'^\S+\s+(PASS|FAIL)\s', re.M)
TASK = re.compile(r'^\[(\d+)/(\d+)\]', re.M)


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except (OSError, TypeError):
        return False


def live(job):
    """Done/total for the running job, from its log."""
    try:
        text = (ROOT / job['log']).read_text(errors='ignore')
    except (OSError, KeyError):
        return None
    kind, total = job.get('kind'), TOTAL.get(job.get('kind'))
    if kind == 'coding':
        m = TASK.findall(text)
        return dict(done=int(m[-1][0]), total=int(m[-1][1])) if m else dict(done=0, total=5)
    if kind == 'concurrency':
        return dict(done=sum(1 for l in text.splitlines() if '"verdict"' in l), total=1)
    if kind == 'speed':
        return dict(done=sum(1 for l in text.splitlines() if l.startswith('{') and '"case"' in l), total=total)
    if job['desc'].startswith('Smoke') and kind == 'family':
        total = 3
    return dict(done=len(CASE.findall(text)), total=total, last=(text.strip().splitlines() or [''])[-1][:160])


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')


def kind_of(desc):
    """best_queue jobs have no kind: tell it from the description (its log shows progress the same way)."""
    d = desc.lower()
    for k, v in (('mini en', 'mini-en'), ('mini lang', 'mini-lang'), ('family standard', 'family'), ('family hard', 'hard'),
                 ('family expert', 'expert')):
        if d.startswith(k):
            return v
    return 'coding'   # agent benches, vision: their logs count tasks as [i/n]


def read_queue():
    """The progress of the queue running now, else of the one updated last."""
    found = []
    for pat in QUEUES:
        for f in (ROOT / 'results').glob(pat):
            try:
                d = json.loads(f.read_text())
            except (OSError, ValueError):
                continue
            d['file'] = f.name
            found.append((alive(d.get('pid')), d.get('updated') or f.stat().st_mtime, d))
    if not found:
        return None
    d = max(found, key=lambda x: (x[0], x[1]))[2]
    for j in d.get('jobs', []):
        j.setdefault('kind', kind_of(j.get('desc', '')))
        if 'log' not in j and 'n' in j:   # best_queue's log name (best_queue.main)
            j['log'] = f"results/bench-logs/best-{j['n']:03d}-{slug(j['model'])}-{slug(j['desc'])}.log"
    return d


def status():
    d = read_queue()
    if d is None:
        return dict(running=False, jobs=[], note='The bench queue has not run yet.')
    d['running'] = alive(d.get('pid'))
    now = time.time()
    # typical minutes per kind of job, from the ones finished in this queue
    took = {}
    for j in d['jobs']:
        if j.get('state') in ('done', 'failed') and j.get('started') and j.get('ended'):
            took.setdefault(j['kind'], []).append(j['ended'] - j['started'])
    typical = {k: sorted(v)[len(v) // 2] for k, v in took.items()}
    left_s, unknown = 0.0, False
    for j in d['jobs']:
        if j.get('state') == 'running':
            if not d['running']:
                j['state'] = 'stopped'
            else:
                j['elapsed_s'] = now - j['started']
                j['progress'] = live(j)
        if j.get('state') in ('pending', 'running'):
            t = typical.get(j['kind'])
            if t:
                left_s += max(0.0, t - j.get('elapsed_s', 0))
            else:
                unknown = True   # no job of this kind finished yet: a total would be too low
    d['left_s'] = left_s if typical and not unknown else None
    try:   # the score of each finished job, from its run (scorecard reads every bench's results)
        import scorecard
        all_runs, _ = scorecard.runs()
        for j in d['jobs']:
            if str(j.get('state', '')).startswith('done') and j.get('started'):
                b, m = scorecard.bench_of_job(j.get('desc')), scorecard.canon(j.get('model'))
                since = time.strftime('%Y-%m-%d %H:%M', time.localtime(j['started'] - 60))
                rs = [r for r in all_runs if r['bench'] == b and r['model'] == m and (r['date'] or '') >= since]
                if rs:
                    r = max(rs, key=lambda r: r['date'])
                    j['score'], j['run'] = f"{r['score']}/{r['total']}", r['run']
    except Exception:
        pass
    d['counts'] = {s: sum(1 for j in d['jobs'] if j.get('state', '').startswith(s)) for s in ('done', 'running', 'pending', 'failed', 'stopped')}
    return d


def queue_script(progress_file):
    """The script that writes a progress file, and the environment it needs to start now."""
    name = progress_file or PROGRESS.name
    fixed = {'bench-progress.json': 'resume_queue.py', 'best-progress.json': 'best_queue.py', 'smoke-progress.json': 'smoke_queue.py'}
    if name in fixed:
        return ROOT / 'results' / fixed[name], {}
    m = re.fullmatch(r'full-([a-z0-9]+)-progress\.json', name)
    if m:   # one-off queues built on best_queue (results/full_iq3.py) wait for the night unless START_AT says now
        return ROOT / 'results' / f'full_{m.group(1)}.py', {'START_AT': '00:00'}
    raise ValueError(f'no known queue script for {name}')


def job_log_tail(n, lines=60):
    """The end of a queue job's log."""
    d = read_queue() or {}
    j = next((j for j in d.get('jobs', []) if j.get('n') == n), None)
    if not j or not j.get('log'):
        raise ValueError('no log for that job')
    try:
        text = (ROOT / j['log']).read_text(errors='ignore')
    except OSError:
        return dict(job=j.get('desc'), log=j['log'], text='(no log yet)')
    return dict(job=j.get('desc'), model=j.get('model'), log=j['log'], text='\n'.join(text.splitlines()[-lines:]))


def start():
    st = status()
    if st.get('running'):
        return dict(ok=True, note='already running')
    script, env = queue_script(st.get('file'))
    if subprocess.run(['pgrep', '-f', 'dropbox_bench|agent_bench|lab.py speed'], capture_output=True).returncode == 0:
        raise ValueError('another bench is running; wait for it to finish')
    out = ROOT / 'results' / (script.stem.replace('_', '-') + '.out')
    subprocess.Popen([str(PY), str(script)], cwd=ROOT, start_new_session=True, env={**os.environ, **env},
                     stdout=open(out, 'a'), stderr=subprocess.STDOUT)
    return dict(ok=True, note='started')


def stop():
    """Stop the queue and the bench it is running (its whole process group); mini is resumed."""
    st = status()
    pid = st.get('pid')
    if not st.get('running'):
        return dict(ok=True, note='not running')
    try:
        os.killpg(os.getpgid(pid), signal.SIGTERM)
    except ProcessLookupError:
        pass
    for _ in range(20):
        if not alive(pid):
            break
        time.sleep(0.5)
    # mini is resumed by the queue's own cleanup; if it was killed hard, resume it here
    for p in subprocess.run(['pgrep', '-f', 'share/dropbox/mini/mini.py'], capture_output=True, text=True).stdout.split():
        for q in [p] + subprocess.run(['pgrep', '-P', p], capture_output=True, text=True).stdout.split():
            try:
                os.kill(int(q), signal.SIGCONT)
            except ProcessLookupError:
                pass
    return dict(ok=True, note='stopped')


# ---------------------------------------------------------------- the GPU bench queue (results/bench_queue.py)
# 2026-12-07 (owner: "I also want a way to restart the current benches from GLM lab after the restart"): the queue that
# `agentbench smoke|start|stop` runs (results/queue.json), shown and started/stopped from the app.

def gpu_queue():
    """The entries of results/queue.json and whether its worker runs; the text `bench_queue.py list` prints."""
    out = subprocess.run([str(PY), 'results/bench_queue.py', 'list'], cwd=ROOT, capture_output=True, text=True, timeout=60).stdout
    q = json.loads((ROOT / 'results' / 'queue.json').read_text()) if (ROOT / 'results' / 'queue.json').exists() else {'entries': []}
    keep = ('id', 'what', 'models', 'state', 'added', 'started', 'ended', 'estimate_min')
    entries = [{k: e.get(k) for k in keep} for e in q['entries'] if e.get('state') in ('running', 'waiting', 'held')]
    recent = [{k: e.get(k) for k in keep} for e in q['entries'] if e.get('state') in ('done', 'failed')][-8:]
    return dict(worker=out.splitlines()[0] if out else '', running='worker: running' in out, entries=entries, recent=recent, text=out)


def gpu_queue_action(what, entry=None):
    """start: the worker picks up the waiting entries (a stopped entry reruns first; finished work is not redone);
    stop: the worker and its running entry stop safely (mini resumed), the entry waits again first in line;
    release: a held entry (queued "after tuning") waits for its turn."""
    if what not in ('start', 'stop', 'release'):
        raise ValueError('start, stop or release')
    if what == 'release' and not str(entry or '').isdigit():
        raise ValueError('release needs the entry number')
    r = subprocess.run([str(PY), 'results/bench_queue.py', what, *([str(entry)] if what == 'release' else [])], cwd=ROOT,
                       capture_output=True, text=True, timeout=180)
    return dict(ok=r.returncode == 0, note=(r.stdout or r.stderr).strip()[-300:])

