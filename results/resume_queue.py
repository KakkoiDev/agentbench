#!/usr/bin/env python3
"""Every bench for the Ollama models, model by model, smallest model first (2026-11-20), skipping whatever
already finished. Safe to run again at any time, e.g. after a reboot:

    cd ~/Code/colibri-poc && nohup .venv/bin/python results/resume_queue.py > results/resume.out 2>&1 &

A job counts as done when its results file exists (benches write it only at the end), so a job a
reboot interrupted simply runs again. mini (DropBox's assistant) is paused while benches run and
resumed at the end, as the queues did.
"""
import fcntl, json, os, re, shutil, signal, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
PY = str(ROOT / '.venv/bin/python')
OLD = '/Users/kakkoidev/Code/minimaton/main/mini.py'       # harness v3.1
NEXT = '/Users/kakkoidev/Code/minimaton/main/mini-next.py'  # harness v3.2
V33 = '/Users/kakkoidev/Code/minimaton/main/mini-v33.py'   # harness v3.3 (2026-11-22)
# v3.3 on the models that failed v3.2's steps it targets, and Qwen 3.8 27B to check it does not hurt the best model
V33_MODELS = ['gemma4:12b-mlx', 'gemma4:e4b-mlx', 'gpt-oss:20b', 'nemotron-3.5-lightning:30b-a3b-mlx', 'gemma4:26b-mlx',
              'qwen3.6:35b-mlx', 'qwen3.8:27b-mlx', 'gemma4:26b', 'huihui_ai/Qwen3.8-abliterated:27b', 'gemma4:31b-mlx']
# agentic-v5 (15 of Aider's polyglot Exercism tasks, 312 hidden tests) on the strongest coders
V5_MODELS = ['flint:40b', 'qwen3.8:27b-mlx', 'muse-glimmer:30b-nvfp4-dflash', 'qwen3.8:27b-mtp-q4_K_M', 'qwen3.8:27b-dflash2-nvfp4',
             'qwen3.6:35b-mlx']
# arena-v1 (build the strongest Victris Arena bot, 3 rounds with memory) on the strongest coders; each run's best bot
# then enters the league (arena/league.py), and the Arena lab (arena/lab.py) improves one bot against all generations
ARENA_MODELS = ['flint:40b', 'qwen3.8:27b-mlx', 'muse-glimmer:30b-nvfp4-dflash', 'qwen3.8:27b-mtp-q4_K_M', 'qwen3.8:27b-dflash2-nvfp4',
                'qwen3.6:35b-mlx', 'mlxlm/nanbeige4.3-33b-4bit']
# The Arena lab first (asked for on 2026-11-22: the strongest bot possible, to play on the ladder), then the benches:
# fresh ladder games for ./replays, then sessions alternating between the two best coders; more at the very end.
ARENA_LAB_FIRST = ['flint:40b']   # 2026-11-22 later: model benches first, then the lab (only its first session, already started, stays first)
ARENA_LAB = ['qwen3.8:27b-mlx', 'flint:40b'] * 5   # after all the benches, so the pool has every model's bot
# arena-analysis-v1 (diagnose a bot from its behaviour, read ladder games): lighter, so on more models
ANALYSIS_MODELS = ARENA_MODELS + ['gemma4:26b-mlx', 'gpt-oss:20b', 'nemotron-3.5-lightning:30b-a3b-mlx', 'gemma4:12b-mlx', 'gemma4:26b', 'huihui_ai/Qwen3.8-abliterated:27b', 'gemma4:31b-mlx']   # after all the arena benches, so the pool has every model's bot
# the expert family jobs (benches/dropbox/family_expert.py), on the models that saturate the hard suite
EXPERT_MODELS = ['qwen3.8:27b-mlx', 'flint:40b', 'muse-glimmer:30b-nvfp4-dflash', 'qwen3.8:27b-dflash2-nvfp4', 'qwen3.8:27b-mtp-q4_K_M',
                 'gemma4:26b-mlx', 'nemotron-3.5-lightning:30b-a3b-mlx', 'gpt-oss:20b', 'qwen3.6:35b-mlx', 'gemma4:12b-mlx']
MODELS = ['gemma4:12b-mlx', 'qwen3.8:27b-mlx', 'gpt-oss:20b', 'gemma4:e4b-mlx', 'qwen3.6:35b-mlx', 'qwen3.8:27b-dflash2-nvfp4',
          'gemma4:26b-mlx', 'muse-glimmer:30b-nvfp4-dflash', 'nemotron-3.5-lightning:30b-a3b-mlx', 'qwen3.8:27b-mtp-q4_K_M']


def log(*a):
    print(time.strftime('%F %T'), *a, flush=True)


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')


sys.path.insert(0, str(ROOT / 'benches'))
import local_engines  # noqa: E402


def engine_of(m):
    """'mtplx' for 'mtplx/qwen3.8-27b-bare'; None for an Ollama tag."""
    e = m.split('/', 1)[0]
    return e if '/' in m and e in local_engines.ENGINES else None


def arg(m):
    """The --model a bench takes: ollama/<tag>, or <engine>/<id> as is."""
    return m if engine_of(m) else f'ollama/{m}'


def tag(m):
    return m.replace('/', '-').replace(':', '-').replace('.', '-')   # engine models keep their engine: mtplx-bonsai-2-27b


def dropbox_done(job, model, t):
    return (ROOT / 'results' / f'dropbox-{job}-{t}-{slug(model)}' / 'results.json').exists()


def concurrency_done(model):
    return any(json.loads(f.read_text()).get('model') == model for f in (ROOT / 'results' / 'concurrency').glob('concurrency-*.json')) \
        if (ROOT / 'results' / 'concurrency').exists() else False


def coding_done(bench, name):
    return len(list((ROOT / 'results' / f'{bench}-{name}').glob('*/result.json'))) >= {'agentic-v5': 15, 'arena-v1': 3, 'arena-v2': 10, 'arena-analysis-v1': 6}.get(bench, 5)


def arena_entered(run):
    h = ROOT / 'arena' / 'league-history.jsonl'
    return h.exists() and any(json.loads(l).get('run', '').startswith(run + '/') for l in h.read_text().splitlines() if l.strip())


def ladder_fresh(hours=12):
    f = ROOT / 'arena' / 'replays' / 'profiles.json'
    return f.exists() and time.time() - f.stat().st_mtime < hours * 3600


def lab_jobs(models, already):
    """Lab sessions for `models` in order; `already` counts each model's sessions planned before these."""
    J, seen = [], dict(already)
    for m in models:
        i = seen.get(m, 0)
        seen[m] = i + 1
        J.append((f'Arena lab session {i + 1}', m, 'arena-lab', lab_sessions(arg(m)) > i,
                  [PY, '-m', 'arena.lab', 'session', '--model', arg(m), '--minutes', '30']))
    return J, seen


def lab_sessions(model):
    h = ROOT / 'arena' / 'lab' / 'history.jsonl'
    return sum(json.loads(l).get('model') == model for l in h.read_text().splitlines() if l.strip()) if h.exists() else 0


def speed_done(model, case):
    for f in (ROOT / 'results' / 'speed').glob('speed-*.json'):
        try:
            if any(x.get('model') == model and x.get('case') == case for x in json.loads(f.read_text())):
                return True
        except ValueError:
            pass
    return False


def fixed_parallel(model):
    """The speed test v2's parallel run (fixed 256-token replies) exists for this model."""
    for f in (ROOT / 'results' / 'speed').glob('speed-*.json'):
        try:
            if any(x.get('model') == model and x.get('case') == 'parallel-4' and x.get('fixed_len') for x in json.loads(f.read_text())):
                return True
        except ValueError:
            pass
    return False


# Every Ollama model, smallest first (GB on disk), and what each runs. "speed" = lab.py speed only.
ORDER = [('qwen3-vl:8b-instruct', 'speed'), ('gemma4:e2b-mlx', 'speed'), ('gemma4:12b-mlx', 'assistant'),
         ('bonsai-2:27b', 'all+coding13'), ('gemma4:e4b-mlx', 'assistant'), ('gpt-oss:20b', 'all'),
         ('qwen3.8:27b-mtp-q4_K_M', 'all'), ('gemma4:26b-mlx', 'all'), ('qwen3.8:27b-mlx', 'all'),
         ('muse-glimmer:30b-nvfp4-dflash', 'all+coding23'), ('nemotron-3.5-lightning:30b-a3b-mlx', 'all+coding23'),
         ('qwen3.8:27b-dflash2-nvfp4', 'all'), ('flint:40b', 'all+coding13'), ('qwen3.6:35b-mlx', 'all'),
         # 2026-11-23: the user wants these three evaluated too (gemma4:31b-mlx had speed only)
         ('gemma4:26b', 'all'), ('huihui_ai/Qwen3.8-abliterated:27b', 'all'), ('gemma4:31b-mlx', 'all')]
# Models on other engines (benches/local_engines.py), smallest first; each runs with its own server up.
ENGINE_ORDER = [('mtplx/bonsai-2-27b', 'all+coding13'), ('omlx/qwen3.8-27b-oq3h-mtp', 'all'), ('mtplx/qwen3.8-27b-bare', 'all'),
                ('mlxlm/nanbeige4.3-33b-4bit', 'all+coding13'), ('mtplx/qwen3.8-27b-optimized', 'all'),
                # streamed from the SSD: at 1-2.5 tokens/s the family jobs would only hit their 10-minute limit, so a lighter set
                ('ds4/glm-5.3-flash-q2', 'light'), ('slotstream/qwen3.8-flash-next:4bit', 'all'),
                ('ds4/qwen3.8-flash-next-q2', 'all'), ('ds4/deepseek-v4.1-flash-q2', 'light')]


# Ollama models on disk now: models deleted to free space (2026-11-23, results/deleted-models/) are skipped
INSTALLED = {l.split()[0] for l in subprocess.run(['ollama', 'list'], capture_output=True, text=True).stdout.splitlines()[1:] if l.strip()}


LAST = {'ds4/glm-5.3-flash-q2'}


def jobs():
    """(description, model, kind, done?, command), model by model in ORDER: speed mode, then (unless
    speed-only) family jobs x2, hard jobs x2, assistant tests in English and in Japanese/French, and
    hard coding (agentic-v4) for models that code, all on harness v3.2."""
    J = []
    fam = lambda m, t: (f'Family jobs {t[-2:]}', m, 'family', dropbox_done('family', m, t), [PY, 'dropbox_bench.py', 'family', '--mini-py', NEXT, '--model', arg(m), '--tag', t])
    hard = lambda m, t: (f'Hard jobs {t[-2:]}', m, 'hard', dropbox_done('family-hard', m, t), [PY, 'dropbox_bench.py', 'family', '--suite', 'hard', '--mini-py', NEXT, '--model', arg(m), '--tag', t])
    mini = lambda m, cases, t: (f'Assistant, {"English" if cases == "en" else "Japanese and French"}', m, 'mini-' + cases, dropbox_done('mini', m, t),
                                [PY, 'dropbox_bench.py', 'mini', '--mini-py', NEXT, '--model', arg(m), '--cases', cases, '--tag', t])
    code = lambda m, b: (f'Coding {b.split("-")[1]}', m, 'coding', coding_done(b, f'{tag(m)}-off-r1'),
                         [PY, 'agent_bench.py', 'run', '--bench', b, '--name', f'{tag(m)}-off-r1', '--model', arg(m), '--thinking', 'off', '--timeout', '900'])
    J.append(('Smoke test of harness v3.2 (family)', 'gemma4:12b-mlx', 'family', dropbox_done('family', 'gemma4:12b-mlx', 'smoke-checks32'),
              [PY, 'dropbox_bench.py', 'family', '--mini-py', NEXT, '--model', 'ollama/gemma4:12b-mlx', '--only', 'ask-delete,fr-agenda,curry-shopping', '--tag', 'smoke-checks32']))
    J.append(('Smoke test of harness v3.2 (languages)', 'gemma4:12b-mlx', 'mini-lang', dropbox_done('mini', 'gemma4:12b-mlx', 'smoke-lang-checks32'),
              [PY, 'dropbox_bench.py', 'mini', '--mini-py', NEXT, '--model', 'ollama/gemma4:12b-mlx', '--cases', 'lang', '--tag', 'smoke-lang-checks32']))
    J.append(('CHECK_SMOKE', None, None, True, None))
    J.append(('Import ladder games (Victris Arena)', 'flint:40b', 'arena-import', ladder_fresh(),
              ['sh', '-c', f'{PY} -m arena.replays fetch --top 30 --limit 40 && {PY} -m arena.replays analyze']))
    lab_first, planned = lab_jobs(ARENA_LAB_FIRST, {})
    J += lab_first
    for m, what in ORDER + ENGINE_ORDER:
        eng = engine_of(m)
        if not eng and m not in INSTALLED:   # deleted to free disk (results/deleted-models/): its remaining jobs wait for a reinstall
            continue
        first = len(J)
        if eng:
            J.append(('Speed mode', m, 'speed', speed_done(m, 'terse'), [PY, 'scripts/speed_openai.py', m]))
        else:
            J.append(('Speed mode', m, 'speed', speed_done(m, 'ctx32k'), [PY, 'lab.py', 'speed', m]))
        J.append(('4 requests at once (smoke)', m, 'concurrency', concurrency_done(m), [PY, 'scripts/concurrency_smoke.py', m]))
        if what == 'light':
            J += [mini(m, 'en', 'checks32-r1'), mini(m, 'lang', 'lang-checks32-r1'), hard(m, f'{tag(m)}-hard-checks32-r1')]
        if what in ('speed', 'light'):
            if eng and any(not j[3] for j in J[first:]):
                J.insert(first, (f'Start the {eng} server', m, 'serve', False, ['SERVE', m]))
                J.append((f'Stop the {eng} server', m, 'serve', False, ['STOP', m]))
            continue
        J += [fam(m, f'{tag(m)}-checks32-r{r}') for r in (1, 2)]
        J += [mini(m, 'en', 'checks32-r1'), mini(m, 'lang', 'lang-checks32-r1')]
        J += [hard(m, f'{tag(m)}-hard-checks32-r{r}') for r in (1, 2)]
        if what != 'assistant' or m == 'gemma4:12b-mlx':
            J.append(code(m, 'agentic-v4'))
        for b in {'all+coding13': ('agentic-v1', 'agentic-v2', 'agentic-v3'), 'all+coding23': ('agentic-v2', 'agentic-v3')}.get(what, ()):
            J.append(code(m, b))
        if m in V33_MODELS:   # harness v3.3
            J += [(f'v3.3 family jobs', m, 'family', dropbox_done('family', m, f'{tag(m)}-checks33-r1'),
                   [PY, 'dropbox_bench.py', 'family', '--mini-py', V33, '--model', arg(m), '--tag', f'{tag(m)}-checks33-r1']),
                  (f'v3.3 hard jobs', m, 'hard', dropbox_done('family-hard', m, f'{tag(m)}-hard-checks33-r1'),
                   [PY, 'dropbox_bench.py', 'family', '--suite', 'hard', '--mini-py', V33, '--model', arg(m), '--tag', f'{tag(m)}-hard-checks33-r1']),
                  (f'v3.3 assistant, English', m, 'mini-en', dropbox_done('mini', m, 'checks33-r1'),
                   [PY, 'dropbox_bench.py', 'mini', '--mini-py', V33, '--model', arg(m), '--cases', 'en', '--tag', 'checks33-r1']),
                  (f'v3.3 assistant, Japanese and French', m, 'mini-lang', dropbox_done('mini', m, 'lang-checks33-r1'),
                   [PY, 'dropbox_bench.py', 'mini', '--mini-py', V33, '--model', arg(m), '--cases', 'lang', '--tag', 'lang-checks33-r1'])]
        if m in V5_MODELS:
            J.append(code(m, 'agentic-v5'))
        if m in ARENA_MODELS:
            run = f'{tag(m)}-off-r1'
            # arena-v2 (2026-11-24): build the bot, it fights, learn from the fights, 10 rounds (20 + 9 x 10 minutes)
            J.append(('Arena bot, 10 rounds of build, fight, learn', m, 'coding', coding_done('arena-v2', run),
                      [PY, 'agent_bench.py', 'run', '--bench', 'arena-v2', '--name', run, '--model', arg(m), '--thinking', 'off', '--timeout', '1200']))
            J.append(('Arena league entry', m, 'arena-league', arena_entered(f'arena-v2-{run}'),
                      [PY, '-m', 'arena.league', 'challenge-run', f'results/arena-v2-{run}', '--label', tag(m), '--model', arg(m)]))
        if m in ANALYSIS_MODELS:
            J.append(('Arena analysis (diagnose bots, read ladder games)', m, 'coding', coding_done('arena-analysis-v1', f'{tag(m)}-off-r1'),
                      [PY, 'agent_bench.py', 'run', '--bench', 'arena-analysis-v1', '--name', f'{tag(m)}-off-r1', '--model', arg(m), '--thinking', 'off', '--timeout', '600']))
        if m in EXPERT_MODELS and (ROOT / 'benches' / 'dropbox' / 'family_expert.py').exists():
            J.append(('Expert jobs', m, 'expert', dropbox_done('family-expert', m, f'{tag(m)}-expert-checks33-r1'),
                      [PY, 'dropbox_bench.py', 'family', '--suite', 'expert', '--mini-py', V33, '--model', arg(m), '--tag', f'{tag(m)}-expert-checks33-r1']))
        if eng and any(not j[3] for j in J[first:]):   # its server runs around its benches only
            J.insert(first, (f'Start the {eng} server', m, 'serve', False, ['SERVE', m]))
            J.append((f'Stop the {eng} server', m, 'serve', False, ['STOP', m]))
    J += lab_jobs(ARENA_LAB, planned)[0]   # the Arena lab again, once every model's arena bench is in the league
    # ds4's GLM-5.3-Flash answers at 0.05 tokens/s (smoke test 2026-11-22, cause unknown): its jobs go last, so it delays nothing
    J = [j for j in J if j[1] not in LAST] + [j for j in J if j[1] in LAST]
    return J


def downloads():
    """Restart the model downloads (results/downloads.sh: SlotStream's Qwen MLX, then ds4's GLM-5.3-Flash Q2
    and Qwen3.8-Flash-Next Q2, one after another; huggingface resumes partial files)."""
    if subprocess.run(['pgrep', '-f', 'downloads.sh|hf download'], capture_output=True).returncode == 0:
        return
    subprocess.Popen(['sh', 'results/downloads.sh'], cwd=ROOT, start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log('downloads restarted')


def minis():
    out = subprocess.run(['pgrep', '-f', 'share/dropbox/mini/mini.py'], capture_output=True, text=True).stdout.split()  # DropBox's installed mini
    return [int(p) for p in out if int(p) != os.getpid()]


def pause(on):
    for pid in minis():
        try:
            os.kill(pid, signal.SIGSTOP if on else signal.SIGCONT)
            for c in subprocess.run(['pgrep', '-P', str(pid)], capture_output=True, text=True).stdout.split():
                os.kill(int(c), signal.SIGSTOP if on else signal.SIGCONT)
        except ProcessLookupError:
            pass
    log('mini', 'paused' if on else 'resumed', minis())


def stop_models():
    try:
        ps = json.load(urllib.request.urlopen('http://127.0.0.1:11434/api/ps', timeout=10))
        for m in ps.get('models', []):
            subprocess.run(['ollama', 'stop', m['name']], capture_output=True)
    except Exception:
        pass
    time.sleep(5)


PROGRESS = ROOT / 'results' / 'bench-progress.json'   # read by the lab app's Benches screen
LOGS = ROOT / 'results' / 'bench-logs'


def write_progress(todo, states, current=None):
    rows = []
    for n, (desc, model, kind, done, cmd) in enumerate(todo):
        if cmd is None:
            continue
        st = states.get(n) or {'state': 'done (earlier)' if done else 'pending'}
        rows.append(dict(n=n, desc=desc, model=model, kind=kind, **st))
    tmp = PROGRESS.with_suffix('.tmp')
    try:   # 2026-11-23: a full disk made this raise and killed the queue; the progress file is only for the lab app
        tmp.write_text(json.dumps(dict(pid=os.getpid(), updated=time.time(), current=current, jobs=rows), indent=1))
        tmp.replace(PROGRESS)
    except OSError as ex:
        log('could not write progress:', ex)


def wait_for_disk(min_gb=15):
    """Wait (instead of failing jobs) while the disk is nearly full: swap and results need room."""
    warned = False
    while shutil.disk_usage(ROOT).free / 1e9 < min_gb:
        if not warned:
            log(f'less than {min_gb} GB free on disk; waiting for space')
            warned = True
        time.sleep(300)


def stop_stray_engines():
    """Stop engine servers of ours left running by an earlier queue that died (2026-11-24: an mtplx server ran 31 h,
    holding swap and its port). Only processes listening on an engine port whose command runs from this repository."""
    for e in local_engines.ENGINES.values():
        out = subprocess.run(['lsof', '-ti', f"tcp:{e['port']}", '-sTCP:LISTEN'], capture_output=True, text=True).stdout.split()
        for pid in out:
            cmd = subprocess.run(['ps', '-p', pid, '-o', 'command='], capture_output=True, text=True).stdout
            # ours: run from this repository, or (mlx-vlm, from its own venv) with its working folder in it (2026-12-06:
            # a stopped kv_check left its mlx-vlm server on 8098 and the next script found the port taken)
            cwd = subprocess.run(['lsof', '-a', '-p', pid, '-d', 'cwd', '-Fn'], capture_output=True, text=True).stdout
            if str(ROOT) in cmd or f'n{ROOT}' in cwd:
                log('stopping a leftover engine server:', pid, cmd.strip()[:120])
                try:
                    os.kill(int(pid), signal.SIGTERM)
                    for _ in range(40):   # a server busy reading a prompt can take a while (2026-12-07: one stayed up)
                        time.sleep(0.5)
                        os.kill(int(pid), 0)
                    log('it did not stop in 20 s: killing it', pid)
                    os.kill(int(pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass


def main():
    # Model downloads are started from the lab app's Downloads screen only (lab_app/heavy.py).
    while True:  # Ollama starts with the session after a reboot
        try:
            urllib.request.urlopen('http://127.0.0.1:11434/api/version', timeout=5)
            break
        except Exception:
            log('waiting for Ollama')
            time.sleep(30)
    global _qlock
    _qlock = open(ROOT / 'results' / '.queue.lock', 'w')
    try:   # one queue at a time (the supervisor may try to start one while another runs)
        fcntl.flock(_qlock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit('another queue is running')
    busy = subprocess.run(['pgrep', '-fl', 'dropbox_bench|agent_bench|speed_test|speed/speed.py|lab.py speed'], capture_output=True, text=True).stdout
    if [l for l in busy.splitlines() if 'deepseek/' not in l]:   # DeepSeek's hosted runs use no GPU and run beside the queue
        sys.exit('a bench is already running; not starting a second one')
    stop_stray_engines()
    LOGS.mkdir(exist_ok=True)
    pause(True)
    todo, states, stoppers, skip_model = jobs(), {}, {}, None
    try:
        log(f'{sum(not d for _, _, _, d, c in todo if c)} jobs to run, {sum(d for _, _, _, d, c in todo if c)} already done')
        write_progress(todo, states)
        for n, (desc, model, kind, done, cmd) in enumerate(todo):
            if desc == 'CHECK_SMOKE':
                rows = [r for f in ('results/dropbox-family-smoke-checks32-gemma4-12b-mlx/results.json',
                                    'results/dropbox-mini-smoke-lang-checks32-gemma4-12b-mlx/results.json')
                        if Path(f).exists() for r in json.loads(Path(f).read_text())['rows']]
                crash = [r['id'] for r in rows if r.get('why') and str(r['why'][0]).startswith('error')
                         and not any(k in r['why'][0] for k in ('pi took longer', 'pi exited'))]
                if crash:
                    log('SMOKE_FAILED: harness v3.2 crashed on', crash, '- stopping')
                    states['smoke'] = {'state': 'failed'}
                    write_progress(todo, states)
                    return
                log('SMOKE_OK')
                continue
            if done:
                continue
            wait_for_disk()
            if cmd[0] == 'SERVE':
                stop_models()   # free Ollama's memory first
                try:
                    stoppers[model] = local_engines.serve(model)
                    states[n] = {'state': 'done', 'started': time.time(), 'ended': time.time()}
                    log('server up for', model)
                except Exception as ex:
                    states[n] = {'state': 'failed', 'error': str(ex)[:300]}
                    skip_model = model
                    log('server failed for', model, ex)
                write_progress(todo, states)
                continue
            if cmd[0] == 'STOP':
                if model in stoppers:
                    stoppers.pop(model)()
                states[n] = {'state': 'done' if skip_model != model else 'failed'}
                skip_model = None
                write_progress(todo, states)
                continue
            if skip_model == model:   # its server did not start
                states[n] = {'state': 'failed', 'error': 'server did not start'}
                write_progress(todo, states)
                continue
            if not engine_of(model):
                stop_models()
            logf = LOGS / f'{n:03d}-{slug(model)}-{slug(desc)}.log'
            states[n] = {'state': 'running', 'started': time.time(), 'log': str(logf.relative_to(ROOT))}
            write_progress(todo, states, current=n)
            log('start', model, desc)
            with open(logf, 'w') as out:
                rc = subprocess.run(cmd, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT).returncode
            states[n].update(state='done' if rc == 0 else 'failed', ended=time.time(), rc=rc)
            write_progress(todo, states)
            log('end', model, desc, 'rc', rc)
        stop_models()
        log('ALL_QUEUES_DONE')
    finally:
        for stop in stoppers.values():   # never leave an engine server running
            stop()
        write_progress(todo, states)
        pause(False)


if __name__ == '__main__':
    main()
