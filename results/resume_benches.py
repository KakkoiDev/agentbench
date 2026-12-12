#!/usr/bin/env python3
"""Benches resumed (asked for on 2026-12-04: "resume the benches. smoke tests to make sure that all the models that are
planned in the bench are well setup. benches from the fastest to the longest").

1. Smoke: every planned model, one at a time: on disk, its window, its server starts (load time), a direct question with
   a known answer (thinking off), then 2 GSM8K items through pi and agentbox's harness (thinking high), as the benches
   run it. The steering direction is built first if it is missing (the steer variant needs it). Results:
   results/smoke-setup.json. A model that fails its smoke gets no benches.
2. A harness round (--round=h1, h2, ...; --models=a,b to narrow it): the first and middle benches (family standard
   and hard, calendar, mini en and lang, agentic-v1 to v4, general quick; vision once) on each model, sorted by
   expected length, shortest first, each round under its own run names. Between rounds the harness is improved from
   the failures. Later (2026-12-04 plan): the winner on the long benches, then changes to the model itself.

mini: paused only while a job runs. Between jobs the models are unloaded and mini is resumed; when it picks up waiting
requests the queue waits until it is done (at most 30 minutes) before the next job. A job that finished (DONE) is
skipped, so this can be started again at any time:
    cd ~/Code/colibri-poc && nohup .venv/bin/python results/resume_benches.py >> results/resume-benches.out 2>&1 &
    ... --smoke-only
"""
import json, os, signal, subprocess, sys, time, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import best_queue as BQ   # noqa: E402
import full_iq3 as F   # noqa: E402
import local_engines   # noqa: E402

RQ, ROOT, PY = BQ.RQ, BQ.ROOT, BQ.PY
MLXPY = str(Path.home() / 'Code/mlx-vlm-inkling/.venv/bin/python')
G = ROOT / 'benches/general'
O3, O4 = 'inkling-2-mini:26b-a5b-iq3', 'inkling-2-mini:26b-a5b-nvfp4'
X3, XN, XS = 'mlxvlm/inkling-2-mini-mlx-3bit', 'mlxvlm/inkling-2-mini-mlx-3bit-nowait', 'mlxvlm/inkling-2-mini-mlx-3bit-steer'
Q4 = 'mlxvlm/qwen4-35b-a3b-4bit-text-ple'
Q3, Q3P = 'mlxvlm/qwen4-35b-a3b-3bit-text', 'mlxvlm/qwen4-35b-a3b-3bit-text-ple'   # 2026-12-04: whole in memory / table on disk
PLANNED = [O3, O4, X3, XN, XS, Q4, Q3, Q3P]
# the model changes' strength (results/full_model.py); the variant servers read them as they load
os.environ.update(NOWAIT_BIAS='8', STEER_ALPHA='1.0', STEER_FILE=str(ROOT / 'results/steer/direction.npz'))
SMOKE = ROOT / 'results' / 'smoke-setup.json'
BQ.PROGRESS = ROOT / 'results' / 'resume-benches-progress.json'   # per round below

# expected minutes (medians of the earlier runs on this Mac; a guess where there were none)
MINUTES = {'calendar': 10, 'mini en': 38, 'mini lang': 22, 'family standard': 4, 'family hard': 7, 'family expert': 82,
           'vision-v1': 2, 'vision-v2': 2, 'vision-v3': 18, 'agentic-v1': 12, 'agentic-v2': 30, 'agentic-v3': 60, 'agentic-v4': 60,
           'agentic-v5': 120, 'agentic-v6': 150, 'aider-polyglot': 600, 'repo-explore': 240, 'general quick': 30, 'general 30': 90, 'general 0': 240, 'general api 30': 60, 'drift': 10,
           'music-code-v1': 90, 'media-v1': 120, 'media-v2': 120, 'penpot-v1': 120, 'penpot-v2': 120}


def minutes(desc):
    return next((v for k, v in sorted(MINUTES.items(), key=lambda kv: -len(kv[0])) if desc.startswith(k)), 60)


def general(model, name, limit, extra=(), api=False):
    cmd = [PY, 'general_bench.py', 'run', '--model', BQ.pi_model(model), '--name', name, '--limit', str(limit), *extra]
    if api:
        cmd += ['--driver', 'api']
    return BQ.raw(f"general {'api ' if api else ''}{'quick' if limit == 10 else limit} {name}", model, cmd)


def mlx_step(desc, args):   # no server: the script loads the MLX weights itself
    return dict(desc=desc, model='mlx-direct', run=f'results/best-markers/mlx-direct-{RQ.slug(desc)}', cmd=[MLXPY, *args], after=None)


CORE = [O3, O4, X3, Q4]   # the models that compete; the nowait/steer changes come later (the model phase)
ROUND = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--round=')), 'h1')
ONLY = next((a.split('=', 1)[1].split(',') for a in sys.argv if a.startswith('--models=')), None)


def retag(j, rnd):
    """The same job under this round's name, so every harness round keeps its own results."""
    cmd = list(j['cmd'])
    for flag in ('--name', '--tag'):
        if flag in cmd:
            cmd[cmd.index(flag) + 1] += f'-{rnd}'
    return dict(j, cmd=cmd, run=f"results/best-markers/{RQ.slug(j['model'])}-{RQ.slug(j['desc'])}-{rnd}")


def round_jobs(m, rnd):
    """The first and middle benches (2026-12-04: "drop the last tests for now and improve the harness as much as possible
    and loop repeat the first and middle runs"): mini's assistant benches and agentbox's coding and general benches."""
    by = {j['desc']: j for j in BQ.new_model_jobs(m)}
    J = [by['family standard'], by['family hard'], F.calendar(m), F.mini128('lang', m), F.mini128('en', m),
         *[F.ab3(b, m) for b in ('agentic-v1', 'agentic-v2', 'agentic-v3', 'agentic-v4')], general(m, 'quick', 10)]
    if rnd == 'h1' and m == O3:   # vision: the model alone, no harness: once (the 4-bit's runs are done)
        J += [by[f'vision-v{i} think on'] for i in (1, 2, 3)]
    return [F.quiet(retag(j, rnd)) for j in J]


def jobs():
    ok = smoke_ok()
    models = [m for m in (ONLY or CORE) if m in ok]
    J = [j for m in models for j in round_jobs(m, ROUND)]
    return sorted(J, key=lambda j: minutes(j['desc']))   # shortest first; same length keeps the model order


# --- smoke -----------------------------------------------------------------------------------------------------------

def chat(url, body, timeout=600):
    req = urllib.request.Request(url, json.dumps(body).encode(), {'Content-Type': 'application/json'})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r), time.time() - t0


QUESTION = 'What is 17 times 23? Reply with the number only.'


def used_gb():
    """Memory in use on the Mac (wired + active + compressed), as Activity Monitor's "Memory Used" roughly."""
    out = subprocess.run(['vm_stat'], capture_output=True, text=True).stdout
    page = int(out.split('page size of ')[1].split()[0])
    v = {l.split(':')[0].strip(): int(l.split(':')[1].strip().rstrip('.')) for l in out.splitlines()[1:] if ':' in l and l.split(':')[1].strip().rstrip('.').isdigit()}
    return round((v.get('Pages wired down', 0) + v.get('Pages active', 0) + v.get('Pages occupied by compressor', 0)) * page / 1e9, 1)


def smoke_target(m):
    """The engine's own chat URL and model name (2026-12-11: the smoke sent every engine model to 8098, mlx-vlm's port,
    so no llama.cpp model could pass it; llama.cpp entries have no 'id')."""
    engine = m.split('/', 1)[0]
    return (f"http://127.0.0.1:{local_engines.ENGINES[engine]['port']}/v1/chat/completions",
            local_engines.MODELS[m].get('id', m.split('/', 1)[1]))


def smoke_one(m):
    r = dict(model=m, at=time.strftime('%F %T'), idle_gb=used_gb())
    stop = None
    import threading
    peak, done_ = [r['idle_gb']], threading.Event()

    def sample():
        while not done_.wait(2):
            peak.append(used_gb())
    threading.Thread(target=sample, daemon=True).start()
    try:
        engine = RQ.engine_of(m)
        if engine:
            r['on_disk'] = Path(local_engines.MODELS[m]['path']).exists()
            r['window'] = local_engines.MODELS[m].get('ctx')
            if not r['on_disk']:
                raise RuntimeError('model folder missing')
            t0 = time.time()
            stop = local_engines.serve(m)
            r['load_s'] = round(time.time() - t0)
            url, name = smoke_target(m)
            out, s = chat(url, dict(model=name, max_tokens=64,
                          reasoning_effort='none', messages=[dict(role='user', content=QUESTION)]))
            answer = out['choices'][0]['message'].get('content') or ''
        else:
            r['on_disk'] = BQ.installed(m)
            if not r['on_disk']:
                raise RuntimeError('not in ollama list')
            params = subprocess.run(['ollama', 'show', m, '--parameters'], capture_output=True, text=True).stdout
            r['window'] = next((int(l.split()[1]) for l in params.splitlines() if l.startswith('num_ctx')), None)
            t0 = time.time()
            out, s = chat('http://127.0.0.1:11434/api/chat', dict(model=m, think=False, stream=False, messages=[dict(role='user', content=QUESTION)]))
            r['load_s'] = round(time.time() - t0)
            answer = out['message'].get('content') or ''
        r['answer'] = answer.strip()[:80]
        r['answer_ok'] = '391' in answer
        # through the harness, as the benches run it
        name = 'smoke'
        cmd = [PY, 'general_bench.py', 'run', '--model', BQ.pi_model(m), '--name', name, '--suites', 'gsm8k', '--limit', '2', '--limit-s', '900']
        t0 = time.time()
        rc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=2400)
        r['harness_s'] = round(time.time() - t0)
        res = [json.loads(p.read_text()) for p in (ROOT / 'results' / f"general-v1-{BQ.pi_model(m).replace('/', '-').replace(':', '-')}-{name}"
                                                   / 'gsm8k').glob('*/result.json')]
        r['harness'] = f"{sum(1 for x in res if x.get('passed'))}/{len(res)} correct, rc {rc.returncode}"
        r['harness_ok'] = rc.returncode == 0 and len(res) == 2 and not any(x.get('timed_out') for x in res)
        if rc.returncode:
            r['harness_err'] = (rc.stderr or rc.stdout)[-400:]
    except Exception as e:
        r['error'] = str(e)[:300]
    finally:
        done_.set()
        r['peak_gb'] = max(peak)
        r['model_gb'] = round(max(peak) - r['idle_gb'], 1)   # what loading and running it added
        if stop:
            stop()
        RQ.stop_models()
    r['ok'] = bool(r.get('answer_ok') and r.get('harness_ok'))
    return r


def smoke_ok():
    try:
        return {m for m, r in json.loads(SMOKE.read_text()).items() if r.get('ok')}
    except (OSError, ValueError):
        return set()


def smoke(models=None):
    models = models or PLANNED
    done = json.loads(SMOKE.read_text()) if SMOKE.exists() else {}
    if XS in models and not (ROOT / 'results/steer/direction.npz').exists():   # the steer variant needs it
        RQ.log('smoke: building the steering direction')
        RQ.pause(True)
        try:
            subprocess.run([MLXPY, str(G / 'steer_build.py'), '--model', str(ROOT / 'models/mlx/inkling-2-mini-mlx-3bit')], cwd=ROOT)
        finally:
            RQ.pause(False)
    for m in models:
        if done.get(m, {}).get('ok'):
            continue
        yield_to_mini()
        RQ.pause(True)
        try:
            RQ.log('smoke start', m)
            done[m] = smoke_one(m)
            RQ.log('smoke end', m, json.dumps(done[m])[:400])
        finally:
            RQ.pause(False)
        SMOKE.write_text(json.dumps(done, indent=1))
    return done


# --- mini first ------------------------------------------------------------------------------------------------------

def yield_to_mini(grace=20, cap=1800):
    """Between jobs: mini runs; if it picks up work (a pi under it), wait until it is done."""
    RQ.stop_models()
    RQ.pause(False)
    time.sleep(grace)
    t0 = time.time()
    while time.time() - t0 < cap:
        kids = [p for pid in RQ.minis() for p in subprocess.run(['pgrep', '-P', str(pid)], capture_output=True, text=True).stdout.split()]
        if not kids:
            break
        if int(time.time() - t0) % 300 < 10:
            RQ.log('waiting for mini to finish its requests')
        time.sleep(10)
    RQ.stop_models()   # mini's model out of memory before the next job


def full_jobs(m):
    """The full bench (results/pipeline.py full): every bench, uncapped, best mode, under run names ending -full."""
    by = {j['desc']: j for j in BQ.new_model_jobs(m)}
    J = [retag(j, 'full') for j in (by['family standard'], by['family hard'], by['family expert'], F.calendar(m), F.mini128('lang', m),
                                    F.mini128('en', m), *[F.ab3(b, m) for b in ('agentic-v1', 'agentic-v2', 'agentic-v3', 'agentic-v4',
                                                                                 'agentic-v5', 'agentic-v6', 'aider-polyglot')], general(m, 'full', 0))]   # aider-polyglot: 2026-12-06, Python + Go
    if not RQ.engine_of(m):   # Ollama only: vision, and the media, Penpot and music-code benches in agentbench-pages
        J += [retag(by[f'vision-v{i} think on'], 'full') for i in (1, 2, 3)]
        for b in ('music-code-v1', 'media-v1', 'media-v2', 'penpot-v1', 'penpot-v2'):
            J.append(BQ.raw(b, m, ['env', f'BENCHES_DIR={F.PAGES}', BQ.PY, 'agent_bench.py', 'run', '--bench', b, '--name', f'{RQ.slug(m)}-full',
                                   '--model', BQ.pi_model(m), '--thinking', 'high', '--mode', 'best', '--harness', 'agentbox', '--timeout', '3600']))
    return [F.quiet(j) for j in J]


def main(J=None, smoke_models=None, name=None):
    signal.signal(signal.SIGTERM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    RQ.stop_stray_engines()
    try:
        s = smoke(smoke_models)
        RQ.log('SMOKE_DONE', {m: r.get('ok') for m, r in s.items()})
        if '--smoke-only' in sys.argv:
            return
        BQ.PROGRESS = ROOT / 'results' / f'{name or "harness-round-" + ROUND}-progress.json'
        if J is None:
            J = jobs()
        else:   # given jobs: only for models that passed their smoke, shortest first
            ok = smoke_ok()
            import bench_smoke   # a bench whose setup smoke failed for a model is skipped for it (the rest run)
            skip = [j for j in J if j['model'] in ok and j['desc'] in bench_smoke.broken(j['model'])]
            if skip:
                RQ.log('skipped, setup smoke failed (results/bench-smoke.json):', [(j['model'], j['desc']) for j in skip])
            J = sorted([j for j in J if j['model'] in ok and j not in skip], key=lambda j: minutes(j['desc']))
        RQ.log('queue:', len(J), 'jobs, shortest first')
        down = set()   # models found broken mid-run: the rest of their jobs wait for the next run
        for i, j in enumerate(J):
            if (ROOT / j['run'] / 'DONE').exists():
                j['state'] = 'done'
                continue
            if j['model'] in down:
                j['state'] = 'skipped'
                continue
            yield_to_mini()
            stop = None
            RQ.pause(True)
            try:
                if RQ.engine_of(j['model']):
                    try:
                        stop = local_engines.serve(j['model'])
                    except Exception as e:
                        j.update(state='failed', rc=f'server: {str(e)[:200]}')
                        BQ.write_progress(J)
                        continue
                log = ROOT / 'results' / 'bench-logs' / f"resume-{i:03d}-{RQ.slug(j['model'])}-{RQ.slug(j['desc'])}.log"
                j.update(state='running', started=time.time())
                BQ.write_progress(J, i)
                RQ.log('start', j['model'], j['desc'], f"(~{minutes(j['desc'])} min)")
                with open(log, 'w') as out:
                    rc = subprocess.run(j['cmd'], cwd=ROOT, stdout=out, stderr=subprocess.STDOUT).returncode
                if rc == 0:
                    (ROOT / j['run']).mkdir(parents=True, exist_ok=True)
                    (ROOT / j['run'] / 'DONE').touch()
                j.update(state='done' if rc == 0 else 'failed', ended=time.time(), rc=rc)
                BQ.write_progress(J)
                RQ.log('end', j['model'], j['desc'], 'rc', rc)
            finally:
                if stop:
                    stop()
                RQ.pause(False)
            if j.get('state') == 'failed':   # 2026-12-06: a broken setup must not fail every job after it, all night
                RQ.pause(True)
                try:
                    chk = smoke_one(j['model'])
                finally:
                    RQ.pause(False)
                if not chk['ok']:
                    down.add(j['model'])
                    RQ.log('model check failed after', j['desc'], '- skipping the rest of', j['model'], 'this run:', json.dumps(chk)[:300])
                else:
                    RQ.log('model check ok after the failure: the next job starts')
        subprocess.run([PY, 'general_bench.py', 'report'], cwd=ROOT)
        RQ.log(f'ROUND_{ROUND}_DONE')
    finally:
        RQ.stop_models()
        RQ.pause(False)


if __name__ == '__main__':
    main()
