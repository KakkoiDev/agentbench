"""Running benches safely: doctor (preflight), --check (dry run with an estimate), drift stop, heartbeat and status.

Added 2026-11-30 (user: agentbench should have at least the features of the OCR bench framework we compared it with).
agent_bench.py calls these; each also works on its own:

    .venv/bin/python bench_ops.py doctor --model ollama/inkling-2-mini:26b-a5b-nvfp4 --bench media-v1
    .venv/bin/python bench_ops.py status            # every run with a heartbeat: running, finished or stuck

Exit codes (doctor and status), so an agent driving the queue knows what to do next:
    0 ok · 2 blocked: fix something first (the fix is printed) · 6 a run is stuck (no heartbeat for 30 min)
"""
import json, os, re, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STUCK_S = 30 * 60


def _get(url, timeout=5):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read() or b'{}')


def _ollama(url='http://127.0.0.1:11434'):
    try:
        return _get(url + '/api/tags').get('models', []), _get(url + '/api/ps').get('models', []), _get(url + '/api/version').get('version')
    except OSError:
        return None, None, None


def memory():
    """Free-ish memory and swap in GB (macOS: free + inactive + purgeable pages; swap used)."""
    vm = subprocess.run(['vm_stat'], capture_output=True, text=True).stdout
    page = int(re.search(r'page size of (\d+)', vm)[1])
    pages = lambda k: int(re.search(rf'{k}:\s+(\d+)', vm)[1]) if re.search(rf'{k}:\s+(\d+)', vm) else 0
    free = (pages('Pages free') + pages('Pages inactive') + pages('Pages purgeable')) * page / 1e9
    swap = subprocess.run(['sysctl', '-n', 'vm.swapusage'], capture_output=True, text=True).stdout
    used = float(m[1]) / 1024 if (m := re.search(r'used = ([\d.]+)M', swap)) else 0.0
    return round(free, 1), round(used, 1)


def fingerprint(model, url='http://127.0.0.1:11434'):
    """What must not change during a run: the model's weights (Ollama digest), Ollama's version, agentbox's version."""
    fp = {}
    prov, _, mid = model.partition('/')
    if prov == 'ollama':
        tags, _, version = _ollama(url)
        fp['ollama_version'] = version
        fp['model_digest'] = next((m.get('digest') for m in tags or [] if m.get('name') == mid or m.get('model') == mid), None)
    f = Path(__file__).resolve().parent / 'results/bench-agentbox'   # the benches' agentbox (agent_bench.bench_agentbox)
    named = os.path.expanduser(os.environ.get('BENCH_AGENTBOX_BIN') or (f.read_text().strip() if f.exists() else ''))
    ab = named if named and Path(named).exists() else shutil.which('agentbox')
    if ab:
        fp['agentbox_harness'] = harness_hash(ab, model)
    return fp


def harness_hash(ab, model):
    """What agentbox gives this model's runs: its harness parts and every file of their code (2026-12-04: the run
    stopped on any new agentbox version, so a release that changed only the command line, 0.4.0, would have stopped
    the running agentic-v6; the version is still recorded in meta.json, apart from this check)."""
    import hashlib
    try:
        h = json.loads(subprocess.run([ab, 'harness', '-m', model, '--json'], capture_output=True, text=True, timeout=60).stdout)
    except Exception:
        return None
    d = hashlib.sha256()
    for e in h.get('extensions', []):
        d.update(e.get('part', '').encode())
        folder = Path(e['path']).parent
        for f in sorted(folder.rglob('*')):
            rel = f.relative_to(folder).parts   # inside the part's folder: agentbox itself sits in a node_modules
            if f.is_file() and 'node_modules' not in rel and 'test' not in rel:
                d.update(str(f.relative_to(folder)).encode()); d.update(f.read_bytes())
    return f"{','.join(e.get('part', '') for e in h.get('extensions', []))} {d.hexdigest()[:12]}"


def drift(start, model, url='http://127.0.0.1:11434'):
    """The fields that changed since the run started (empty when nothing did)."""
    now = fingerprint(model, url)
    return {k: (start.get(k), now.get(k)) for k in start if start.get(k) != now.get(k)}


SERVICE_GB = {8188: 7, 9001: 5}   # ComfyUI (SD1.5 / ACE-Step loaded), Penpot (Colima VM 4 GB + the keeper's browser)


def wake(port):
    """ComfyUI (8188) and Penpot (9001) run on demand (lean Mac): wake them before the check instead of failing it.
    2026-12-08: after a reboot the smoke run found both asleep and skipped media-v2 and penpot as 'nothing answers'.
    Not when memory is short (the admin, same day: "parallel processing is good, but lets guard against going over
    available memory"): returns why it was not woken, or ''."""
    status = {8188: 'http://127.0.0.1:8188/on-demand/status', 9001: 'http://127.0.0.1:9010/status'}.get(port)
    if not status:
        return ''
    try:   # the supervisors' own status: asking the service itself would wake it
        if json.load(urllib.request.urlopen(status, timeout=5)).get('state') == 'awake':
            return ''
    except (OSError, ValueError):
        return ''   # no supervisor: the check below says whether it answers
    need, (free, _) = SERVICE_GB.get(port, 0), memory()
    if free < need:
        return f'not started: {free:.0f} GB memory free, it needs about {need} GB next to what runs now'
    try:
        if port == 8188:     # comfy-on-demand.py: a real request wakes it and waits until ComfyUI answers
            urllib.request.urlopen('http://127.0.0.1:8188/object_info/CheckpointLoaderSimple', timeout=240).read()
        elif port == 9001:   # penpot on-demand supervisor: /wake answers once Penpot and its MCP connection are ready
            urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:9010/wake', data=b'', method='POST'), timeout=300).read()
    except OSError:
        pass   # the check below reports it


def doctor(model, bench=None, ports=(), url='http://127.0.0.1:11434', need_gb=None):
    """Blockers (each with a fix) and warnings before a run. Returns (blockers, warnings)."""
    blockers, warnings = [], []
    free, swap = memory()
    disk = shutil.disk_usage(ROOT).free / 1e9
    if disk < 5:
        blockers.append((f'only {disk:.0f} GB free on disk', 'free disk space (results and model files need room)'))
    elif disk < 20:
        warnings.append((f'{disk:.0f} GB free on disk', 'free some space before pulling more models'))
    if swap > 8:
        warnings.append((f'{swap:.0f} GB of swap in use: timings will be slow and local models may crash', 'quit big apps or reboot before timing runs'))
    prov, _, mid = model.partition('/')
    tags, loaded, version = _ollama(url)
    if prov == 'ollama':
        if tags is None:
            blockers.append(('Ollama does not answer on ' + url, 'open -a Ollama'))
        else:
            if not any(m.get('name') == mid or m.get('model') == mid for m in tags):
                blockers.append((f'{mid} is not pulled', f'ollama pull {mid}'))
            others = [m['name'] for m in loaded or [] if m.get('name') != mid]
            if others:
                warnings.append((f'other models loaded in Ollama: {", ".join(others)} (they share memory with the run)',
                                 'ollama stop ' + ' '.join(others)))
    if prov == 'deepseek':
        try:
            urllib.request.urlopen('http://127.0.0.1:8096/v1/models', timeout=3).read()
        except OSError:
            blockers.append(('the DeepSeek proxy is not running', '.venv/bin/python benches/deepseek_proxy.py &'))
        sys.path.insert(0, str(ROOT / 'benches'))
        try:
            import deepseek_proxy
            if deepseek_proxy.peak():
                warnings.append(('DeepSeek is in peak hours (double price)', 'runs wait for off-peak on their own'))
            left = deepseek_proxy.cap() - deepseek_proxy.spent()
            if left < 2:
                blockers.append((f'DeepSeek budget nearly spent (${left:.2f} left)', 'raise results/deepseek-budget.json, with the user\'s OK'))
        except Exception as e:  # noqa: BLE001 - the proxy module is optional in a fresh checkout
            warnings.append((f'cannot read DeepSeek spending ({e})', ''))
    for port in ports:
        why = wake(port)
        if why:
            blockers.append((f'port {port} ({bench or "the bench"}): {why}', 'stop other models or apps, or run it when the GPU queue is idle'))
            continue
        try:
            urllib.request.urlopen(f'http://127.0.0.1:{port}/', timeout=10).read()
        except urllib.error.HTTPError:
            pass   # answers: up
        except OSError:
            fix = 'start ComfyUI (Comfy Desktop, or its install headless on 8188)' if port == 8188 else f'start the service on {port}'
            blockers.append((f'nothing answers on port {port}, which {bench or "the bench"} needs', fix))
    if need_gb and free < need_gb:
        warnings.append((f'{free:.0f} GB memory free, the run wants about {need_gb} GB', 'stop other models or apps'))
    lock = ROOT / '.bench.lock'
    if lock.exists():
        import fcntl
        with lock.open() as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(f, fcntl.LOCK_UN)
            except OSError:
                warnings.append(('another GPU bench holds .bench.lock: this run will wait for it', 'bench_ops.py status'))
    return blockers, warnings


def estimate(bench, names):
    """Seconds per task from earlier runs of the same bench (median wall time over every model), for --check."""
    out = {}
    for n in names:
        walls = []
        for f in (ROOT / 'results').glob(f'{bench}-*/{n}/result.json'):
            try:
                walls.append(json.loads(f.read_text())['wall_s'])
            except (OSError, ValueError, KeyError):
                pass
        out[n] = (sorted(walls)[len(walls) // 2], len(walls)) if walls else (None, 0)
    return out


def heartbeat(out_dir, **state):
    """The run's heartbeat: what it is doing now, rewritten at every step."""
    state.update(pid=os.getpid(), updated=time.time())
    tmp = out_dir / f'.heartbeat-{os.getpid()}.tmp'   # one per process: fast_loop.py runs tasks of a bench side by side
    tmp.write_text(json.dumps(state))
    tmp.replace(out_dir / 'heartbeat.json')


def status():
    rows, stuck = [], 0
    for hb in sorted((ROOT / 'results').glob('*/heartbeat.json'), key=lambda p: p.stat().st_mtime, reverse=True)[:30]:
        s = json.loads(hb.read_text())
        age = time.time() - s['updated']
        alive = _alive(s['pid'])
        state = s.get('state', '?')
        if state != 'finished' and not alive:
            state = 'died'
        elif state != 'finished' and age > STUCK_S + (s.get('limit_s') or 0):
            state, stuck = 'stuck', stuck + 1
        rows.append(f"{hb.parent.name:48} {state:9} {s.get('task') or '':22} {s.get('done', 0)}/{s.get('total', 0)}  {age / 60:5.0f} min ago")
    print('\n'.join(rows) or 'no runs with a heartbeat yet')
    return 6 if stuck else 0


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


SECRET = re.compile(r'(sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[0-9A-Z]{16}|xox[bpas]-[A-Za-z0-9-]{10,}'
                    r'|-----BEGIN [A-Z ]*PRIVATE KEY-----|tskey-[A-Za-z0-9-]{20,}|AIza[0-9A-Za-z_-]{35})')


def secret_scan(paths):
    """Files (or folders) about to be published that contain something shaped like a key or token: [(file, match)]."""
    hits = []
    for p in map(Path, paths):
        for f in ([p] if p.is_file() else p.rglob('*')):
            if f.is_file() and f.stat().st_size < 20_000_000:
                try:
                    text = f.read_text(errors='ignore')
                except OSError:
                    continue
                hits += [(str(f), m.group(0)[:12] + '…') for m in SECRET.finditer(text)]
    return hits


def main():
    import argparse
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    d = sub.add_parser('doctor')
    d.add_argument('--model', required=True)
    d.add_argument('--bench', default='')
    d.add_argument('--ollama-url', default='http://127.0.0.1:11434')
    sub.add_parser('status')
    s = sub.add_parser('secrets', help='scan files or folders before publishing')
    s.add_argument('paths', nargs='+')
    a = p.parse_args()
    if a.cmd == 'status':
        sys.exit(status())
    if a.cmd == 'secrets':
        hits = secret_scan(a.paths)
        for f, m in hits:
            print(f'{f}: {m}')
        sys.exit(2 if hits else 0)
    ports = ()
    if a.bench and (ROOT / 'benches' / a.bench / 'tasks.py').exists():
        ports = tuple(int(x) for x in re.findall(r'\d+', (re.search(r'^PORTS\s*=\s*\[([^\]]*)\]', (ROOT / 'benches' / a.bench / 'tasks.py').read_text(), re.M) or [''])[0] or ''))
    blockers, warnings = doctor(a.model, a.bench, ports, a.ollama_url)
    for what, fix in blockers:
        print(f'BLOCKED  {what}\n         fix: {fix}')
    for what, fix in warnings:
        print(f'warning  {what}' + (f'\n         fix: {fix}' if fix else ''))
    if not blockers and not warnings:
        print('ok: ready to run')
    sys.exit(2 if blockers else 0)


if __name__ == '__main__':
    main()
