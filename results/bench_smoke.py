#!/usr/bin/env python3
"""The setup smoke (2026-12-06, the owner: "I want to have the smoke bench fully run on every new model before we start
any other benches, so we know if something is missing and we can fix it, and it won't cut the bench like during the
night and everything fails").

Every bench of the full bench runs ONE short case on the model (10 minutes at most), so a missing piece (a server that is
down, a skill setting, a tool, a port, a model without vision) shows in minutes, before hours of benches depend on it.
It checks the setup, not the model: a case the model gets wrong still counts as set up; a bench that crashes or errors
(exit code not 0) does not, and the full bench then skips that bench for that model (the others run) until it is fixed.

    bench_smoke.py MODEL[,MODEL...] [--all]   smoke the benches the screen does not run (--all: every bench)
    bench_smoke.py report                     what was smoked, per model and bench    -> results/bench-smoke.json
"""
import json, re, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resume_benches as R   # noqa: E402

ROOT, PY = R.ROOT, R.PY
OUT = ROOT / 'results' / 'bench-smoke.json'
LIMIT_S = 600
# the screen (fast_loop.py screen) already runs these on every new model, right after this smoke
SCREENED = re.compile(r'^(family standard|family hard|agentic-v[1-4] |general )')
CASE = {'family standard': 'notes-sort', 'family hard': 'h-reconcile', 'family expert': 'x-expenses',
        'calendar': 'c-add-en',       # uses the calendar skill: the case that would have caught 2026-12-04's settings bug
        'mini en': 'write-file', 'mini lang': 'ja-save'}   # both save a file through mini's tools


def first_task(cmd):
    """The first task of an agent_bench bench, from its tasks.py (BENCHES_DIR as the command sets it)."""
    bench = cmd[cmd.index('--bench') + 1]
    pages = next((c.split('=', 1)[1] for c in cmd if c.startswith('BENCHES_DIR=')), None)
    base = Path(pages) if pages else ROOT / 'benches'
    if (base / bench / 'tasks.json').exists():   # vision benches
        return json.loads((base / bench / 'tasks.json').read_text())['tasks'][0]['id']
    import importlib.util
    spec = importlib.util.spec_from_file_location('t_' + bench.replace('-', '_'), base / bench / 'tasks.py')
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(base / bench))
    spec.loader.exec_module(mod)
    return next(iter(mod.TASKS))


def smoke_cmd(j):
    """The job's command, cut to one case, a 10-minute limit and its own run name (…-smoke)."""
    cmd = list(j['cmd'])
    for flag in ('--name', '--tag'):
        if flag in cmd:
            cmd[cmd.index(flag) + 1] += '-smoke'
    key = next((k for k in CASE if j['desc'].startswith(k)), None)
    if 'dropbox_bench.py' in ' '.join(cmd):
        cmd += ['--only', CASE[key]]
        if '--concurrency' in cmd:
            cmd[cmd.index('--concurrency') + 1] = '1'
        cmd = ['env', f'BENCH_MINI_TIMEOUT={LIMIT_S}', *cmd]
    elif 'general_bench.py' in ' '.join(cmd):
        cmd += ['--limit', '1', '--limit-s', str(LIMIT_S)]
    elif 'vision_bench.py' in ' '.join(cmd):
        cmd += ['--only', first_task(cmd), '--tag', 'smoke', '--timeout', str(LIMIT_S)]
    elif 'agent_bench.py' in ' '.join(cmd):
        if '--only' in cmd:
            cmd[cmd.index('--only') + 1] = first_task(cmd)
        else:
            cmd += ['--only', first_task(cmd)]
        if '--timeout' in cmd:
            cmd[cmd.index('--timeout') + 1] = str(LIMIT_S)
        else:
            cmd += ['--timeout', str(LIMIT_S)]
    return cmd


def load():
    try:
        return json.loads(OUT.read_text())
    except (OSError, ValueError):
        return {}


def broken(m):
    """Benches whose setup smoke failed for this model (the full bench skips them)."""
    return {d for d, r in load().get(m, {}).items() if r.get('rc') != 0}


def smoked(m, jobs):
    have = load().get(m, {})
    return all(j['desc'] in have for j in jobs)


def run(models, every=False):
    res = load()
    for m in models:
        jobs = [j for j in R.full_jobs(m) if every or not SCREENED.match(j['desc'])]
        for j in jobs:
            if res.get(m, {}).get(j['desc'], {}).get('rc') == 0:
                continue   # set up already
            if (ROOT / j['run'] / 'DONE').exists():   # the full bench of it finished: the setup works
                res.setdefault(m, {})[j['desc']] = dict(rc=0, seconds=0, case=['full bench finished'], at=time.strftime('%F %T'))
                OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False))
                continue
            R.yield_to_mini()
            R.RQ.pause(True)
            stop, t0 = None, time.time()
            log = ROOT / 'results' / 'bench-logs' / f"smoke-{R.RQ.slug(m)}-{R.RQ.slug(j['desc'])}.log"
            try:
                R.RQ.log('bench smoke start', m, j['desc'])
                cmd = smoke_cmd(j)
                if R.RQ.engine_of(m):
                    stop = R.local_engines.serve(m)
                with open(log, 'w') as out:
                    rc = subprocess.run(cmd, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT, timeout=LIMIT_S * 3).returncode
            except subprocess.TimeoutExpired:
                rc = 'hung'
            except Exception as e:
                rc = f'error: {str(e)[:200]}'
            finally:
                if stop:
                    stop()
                R.RQ.stop_models()
                R.RQ.pause(False)
            text = log.read_text(errors='replace') if log.exists() else ''
            case = [l.strip()[:160] for l in text.splitlines() if re.search(r'\b(PASS|FAIL|solved|ok |BAD|passed)\b', l)][-2:]
            res.setdefault(m, {})[j['desc']] = dict(rc=rc, seconds=round(time.time() - t0), case=case, log=str(log.relative_to(ROOT)),
                                                    at=time.strftime('%F %T'), last=text.strip().splitlines()[-1][:200] if text.strip() else '')
            OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False))
            R.RQ.log('bench smoke end', m, j['desc'], 'rc', rc, '|', '; '.join(case)[:200])
    return res


def report():
    for m, benches in load().items():
        bad = [d for d, r in benches.items() if r.get('rc') != 0]
        print(f"{m}: {len(benches) - len(bad)}/{len(benches)} benches set up" + (f"; BROKEN: {', '.join(bad)}" if bad else ''))
        for d, r in benches.items():
            print(f"  {'ok  ' if r.get('rc') == 0 else 'FAIL'} {d:28} {r.get('seconds', '?'):>4}s  {'; '.join(r.get('case') or [])[:110]}"
                  + ('' if r.get('rc') == 0 else f"  rc {r.get('rc')}: {r.get('last', '')[:100]}"))


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == 'report':
        report()
    else:
        run(a[0].split(','), every='--all' in a)
