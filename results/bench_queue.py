#!/usr/bin/env python3
"""The bench queue (asked for on 2026-12-04: "a feature to queue the benches, see where the bench is at"): agentbench
smoke/improve/full add an entry to results/queue.json; one worker runs the entries in order, one at a time, through
results/pipeline.py. Only the worker starts runs, so two waiting commands can never start together.

    bench_queue.py add smoke|improve|full MODELS [--next]   add an entry (--next: before the other waiting ones)
    bench_queue.py add ... --hold                   add it held: the worker skips it until it is released
    (a script with a --dry-run runs it first and is not queued if it fails; --no-dry-run skips that)
    bench_queue.py release ID                       a held entry waits again (runs when its turn comes)
    bench_queue.py hold ID...                       waiting entries are held (kept, skipped until released)
    bench_queue.py list                             the running entry and what waits, with time estimates
    bench_queue.py cancel ID                        remove a waiting entry
    bench_queue.py stop                             stop the worker and the running entry (it waits again, first in line)
    bench_queue.py worker                           the worker (started by add; exits when the queue is empty)
"""
import fcntl, json, os, signal, subprocess, sys, time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / 'results'
QUEUE = RES / 'queue.json'
PY = str(ROOT / '.venv/bin/python')
MINUTES = {'smoke': 120, 'improve': 360, 'script': 30}   # per model; full is counted from its jobs


@contextmanager
def locked():
    with open(RES / '.queue.lock', 'w') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        q = json.loads(QUEUE.read_text()) if QUEUE.exists() else {'next': 1, 'entries': []}
        yield q
        tmp = QUEUE.with_suffix('.tmp')
        tmp.write_text(json.dumps(q, indent=1))
        tmp.replace(QUEUE)


def past_minutes(e):
    """How long the same entry took before (2026-12-08: every script was "~30 min"; genui took 220): the median of
    finished runs of the same command, or of the same script with other arguments."""
    try:
        q = json.loads(QUEUE.read_text())
    except (OSError, ValueError):
        return None
    done = [x for x in q['entries'] if x.get('state') == 'done' and x.get('started') and x.get('ended') and x['what'] == e['what']]
    mins = lambda x: (time.mktime(time.strptime(x['ended'], '%Y-%m-%d %H:%M:%S')) - time.mktime(time.strptime(x['started'], '%Y-%m-%d %H:%M:%S'))) / 60
    for same in (lambda x: x['models'] == e['models'], lambda x: x['models'].split()[:1] == e['models'].split()[:1]):
        ms = sorted(mins(x) for x in done if same(x) and mins(x) > 5)   # a run that ended at once crashed or skipped
        if ms:
            return round(ms[len(ms) // 2])
    return None


def estimate(e):
    models = e['models'].split(',')
    if e['what'] == 'script':
        return past_minutes(e) or MINUTES['script']
    if e['what'] == 'full':
        sys.path.insert(0, str(RES))
        import resume_benches as R
        if e['models'] == 'auto':   # the models pipeline.py picks for auto
            import pipeline
            models = pipeline.models_of('auto')
        return sum(R.minutes(j['desc']) for m in models for j in R.full_jobs(m) if not (ROOT / j['run'] / 'DONE').exists())   # finished jobs are skipped
    return MINUTES.get(e['what'], 600) * (2 if e['models'] == 'auto' else len(models))


def worker_pid():
    try:
        with open(RES / '.queue-worker.lock', 'w') as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)   # free: no worker
            return None
    except BlockingIOError:
        try:
            return int((RES / '.queue-worker.pid').read_text())
        except (OSError, ValueError):
            return -1


def start_worker():
    if worker_pid():
        return False
    subprocess.Popen([PY, str(RES / 'bench_queue.py'), 'worker'], cwd=ROOT, start_new_session=True,
                     stdout=open(RES / 'pipeline.out', 'a'), stderr=subprocess.STDOUT)
    return True


def dry_run(what, models):
    """2026-12-08: a script that has a --dry-run (a fake model, seconds, no GPU) runs it before it may join the queue, so
    a broken bench fails here instead of hours into the queue (genui crashed after 3 min; a round ran 3 h without pi)."""
    if what != 'script':
        return True, ''
    script = ROOT / models.split()[0]
    if not script.is_file() or "'--dry-run'" not in script.read_text(errors='replace'):
        return True, 'no dry run for this script'
    try:
        r = subprocess.run([PY, *models.split(), '--dry-run'], cwd=ROOT, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        return False, 'the dry run took over 15 min'
    tail = ' | '.join((r.stdout + r.stderr).strip().splitlines()[-4:])[:600]
    return r.returncode == 0, tail


def add(what, models, first=False, hold=False):
    with locked() as q:
        e = dict(id=q['next'], what=what, models=models, state='held' if hold else 'waiting', added=time.strftime('%F %T'))
        q['next'] += 1
        at = next((i for i, x in enumerate(q['entries']) if x['state'] == 'waiting'), len(q['entries'])) if first else len(q['entries'])
        q['entries'].insert(at, e)
    started = False if hold else start_worker()
    return e, started


def release(i):
    """2026-12-07 (owner: "queue the A/B/C after tuning"): a held entry waits for its turn again."""
    with locked() as q:
        e = next((x for x in q['entries'] if x['id'] == i), None)
        if not e or e['state'] != 'held':
            return f"#{i} is not held" if e else f'no entry #{i}'
        e['state'] = 'waiting'
    start_worker()
    return f'#{i} released: it waits for its turn'



def hold(ids):
    """2026-12-09 (owner: "liquid and flint are clearly the best, lets focus on those 2"): waiting entries are set
    aside, not cancelled; release brings each back."""
    out = []
    with locked() as q:
        for i in ids:
            e = next((x for x in q['entries'] if x['id'] == i), None)
            if not e or e['state'] != 'waiting':
                out.append(f"#{i} is not waiting" if e else f'no entry #{i}')
                continue
            e['state'] = 'held'
            out.append(f'#{i} held (bench_queue.py release {i})')
    return '\n'.join(out)


def log(*a):
    print(time.strftime('%F %T'), 'queue:', *a, flush=True)


def worker():
    lk = open(RES / '.queue-worker.lock', 'w')
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return   # another worker runs
    (RES / '.queue-worker.pid').write_text(str(os.getpid()))
    sys.path.insert(0, str(RES))
    import pipeline
    child = None

    def on_term(*_):
        if child and child.poll() is None:
            os.killpg(child.pid, signal.SIGTERM)
        for f in (RES / '.queue-servers').glob('*'):   # model servers the run started (local_engines.serve notes them)
            try:
                os.killpg(int(f.name), signal.SIGTERM)
            except (ProcessLookupError, ValueError, PermissionError):
                pass
            f.unlink(missing_ok=True)
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, on_term)
    try:
        while True:
            pipeline.wait_turn()   # runs started before the queue existed finish first
            with locked() as q:
                e = next((x for x in q['entries'] if x['state'] == 'waiting'), None)
                if e:
                    e.update(state='running', started=time.strftime('%F %T'), started_t=time.time(), estimate_min=estimate(e))
            if not e:
                log('empty: worker ends')
                return
            log('start', e['id'], e['what'], e['models'])
            child = subprocess.Popen([PY, 'results/pipeline.py', e['what'], e['models']], cwd=ROOT, start_new_session=True,
                                     env=dict(os.environ, BENCH_QUEUE_ENTRY=str(e['id'])))
            rc = child.wait()
            with locked() as q:
                for x in q['entries']:
                    if x['id'] == e['id'] and x['state'] == 'running':
                        x.update(state='done' if rc == 0 else 'failed', ended=time.strftime('%F %T'), rc=rc)
            log('end', e['id'], 'rc', rc)
            if rc:   # 2026-12-08: say it where it is seen, not only in the log
                log(f"FAILED #{e['id']} {e['what']} {e['models']} (exit {rc}); see results/pipeline.out")
                subprocess.run(['osascript', '-e', f'display notification "#{e["id"]} failed (exit {rc}): {e["models"][:80]}" '
                                'with title "Bench queue"'], capture_output=True)
    except KeyboardInterrupt:
        with locked() as q:   # stopped: the running entry waits again, first in line
            for x in q['entries']:
                if x['state'] == 'running':
                    x.update(state='waiting', note='stopped ' + time.strftime('%F %T'))
                    q['entries'].remove(x)
                    q['entries'].insert(next((i for i, y in enumerate(q['entries']) if y['state'] == 'waiting'), len(q['entries'])), x)
                    break
        log('stopped')
    finally:
        (RES / '.queue-worker.pid').unlink(missing_ok=True)


def where():
    """Where the running work is: the step in the logs and the bench jobs running now."""
    import re
    lines = []
    for f in ('fast-loop.out', 'resume-benches.out', 'auto-harness.out', 'pipeline.out'):
        p = RES / f
        if p.exists():
            starts = [l for l in p.read_text(errors='replace').splitlines() if re.match(r'\d{4}-\d\d-\d\d \S+ (start|attempt|improver|smoke start|bench smoke start|smoke: |waiting for the download|building|pipeline )', l)]
            if starts:
                lines.append((starts[-1][:19], f, starts[-1][20:160]))
    lines.sort()
    ps_all = subprocess.run(['ps', '-axo', 'command='], capture_output=True, text=True).stdout
    if not re.search(r'python[\d.]*\s+\S*results/(fast_loop|resume_benches|auto_harness|pipeline)\.py', ps_all):
        lines = []   # nothing runs: the last step in the logs is history
    out = [f'step: {lines[-1][2]} (since {lines[-1][0][11:16]}, {lines[-1][1]})'] if lines else []
    ps = subprocess.run(['ps', '-axo', 'command='], capture_output=True, text=True).stdout.splitlines()
    for c in ps:
        m = re.match(r'^\S*python[\d.]*\s+(\S*(agent_bench|general_bench|dropbox_bench|vision_bench)\.py)\s+(.*)', c)
        if m:
            a = m.group(3).split()
            pick = lambda k: a[a.index(k) + 1] if k in a else ''
            out.append(f"  job: {m.group(2)} {a[0] if a else ''} {pick('--bench') or pick('--suite') or ''} {pick('--only')}".rstrip())
    st = RES / 'auto-harness/state.json'
    if st.exists() and any('auto_harness' in c for c in ps):
        s = json.loads(st.read_text())
        b = s.get('best') or {}
        out.append(f"  improve: attempt {len([a for a in s['attempts'] if isinstance(a['n'], int)])}, best a{b.get('n')} score {b.get('score')}, "
                   f"{s.get('strikes', 0)} of 2 strikes")
    return out


def listing():
    q = json.loads(QUEUE.read_text()) if QUEUE.exists() else {'entries': []}
    run = [e for e in q['entries'] if e['state'] == 'running']
    wait = [e for e in q['entries'] if e['state'] == 'waiting']
    wp = worker_pid()
    print(f"worker: {'running (pid ' + str(wp) + ')' if wp else 'not running' + (' - waiting entries start with: agentbench start' if wait else '')}")
    t = 0
    for e in run:
        el = (time.time() - e.get('started_t', time.time())) / 60
        left = estimate(e) if e['what'] == 'full' else max(0, e.get('estimate_min', estimate(e)) - el)   # full: the jobs not done yet
        t = left
        print(f"RUNNING #{e['id']} {e['what']} {e['models']}: {el:.0f} min so far, ~{left:.0f} min left")
        for l in where():
            print('  ' + l)
    if not run:   # work started outside the queue (before it existed)
        w = where()
        if w:
            t = None
            print('RUNNING outside the queue (started before it):')
        for l in w:
            print('  ' + l)
    for i, e in enumerate(wait, 1):
        m = estimate(e)
        when = 'after the run in progress' if t is None else f'starts in ~{t:.0f} min'
        print(f"WAITING {i}. #{e['id']} {e['what']} {e['models']} (~{m} min, {when}){'  ' + e['note'] if e.get('note') else ''}")
        t = None if t is None else t + m
    for e in [e for e in q['entries'] if e['state'] == 'held']:
        print(f"HELD      #{e['id']} {e['what']} {e['models']} (~{estimate(e)} min; runs after: bench_queue.py release {e['id']})")
    done = [e for e in q['entries'] if e['state'] in ('done', 'failed', 'cancelled')][-5:]
    for e in done:
        print(f"{e['state'].upper():9s} #{e['id']} {e['what']} {e['models']} {e.get('ended', '')}")


def cancel(i):
    with locked() as q:
        for e in q['entries']:
            if e['id'] == i:
                if e['state'] not in ('waiting', 'held'):
                    return f"#{i} is {e['state']}: only a waiting entry can be cancelled (agentbench stop stops the running one)"
                e['state'] = 'cancelled'
                return f"#{i} cancelled"
    return f'no entry #{i}'


def stop():
    wp = worker_pid()
    if wp and wp > 0:
        os.kill(wp, signal.SIGTERM)
        for _ in range(60):
            if not worker_pid():
                break
            time.sleep(1)
    return wp


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == 'add':
        if '--no-dry-run' not in a:
            ok, why = dry_run(a[1], a[2])
            print(f"dry run: {'ok' if ok else 'FAILED'}{': ' + why if why else ''}")
            if not ok:
                sys.exit('not queued: fix the bench first (or add --no-dry-run to queue it anyway)')
        e, started = add(a[1], a[2], first='--next' in a, hold='--hold' in a)
        print(f"queued #{e['id']}: {e['what']} {e['models']}" + (' (held: bench_queue.py release ' + str(e['id']) + ')' if e['state'] == 'held'
                                                                  else '' if started else ' (the worker was already running)'))
    elif a[0] == 'hold' and len(a) > 1:
        print(hold([int(x) for x in a[1:]]))
    elif a[0] == 'release':
        print(release(int(a[1].lstrip('#'))))
    elif a[0] == 'list':
        listing()
    elif a[0] == 'cancel':
        print(cancel(int(a[1].lstrip('#'))))
    elif a[0] == 'stop':
        print('worker stopped' if stop() else 'no worker running')
    elif a[0] == 'start':
        print('worker started' if start_worker() else 'worker already running')
    elif a[0] == 'worker':
        worker()
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
